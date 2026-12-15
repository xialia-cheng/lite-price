# 简比价服务端

Python 3.12。唯一契约见 [OpenAPI](../docs/openapi.yaml)，沿用 Batch 1 与 Batch 2 共 39 个操作。计价只接受同一 SPU 的报价，历史输入必须是已通过过滤的变化点。

## 本地调试

在 server 目录执行一次初始化。先设置 ADMIN_EMAIL，保护好终端中仅展示一次的初始邀请码。管理员密码交互输入，也可临时注入 ADMIN_PASSWORD。不要在命令行参数中传密码。

```sh
uv sync --frozen
cp .env.example .env
chmod 600 .env
sed -i "s/^JWT_SECRET=.*/JWT_SECRET=$(openssl rand -hex 32)/" .env
export ADMIN_EMAIL=owner@example.com
uv run alembic upgrade head
uv run python -m app.cli
uv run uvicorn app.main:app --no-access-log
```

另一终端运行 `uv run python -m app.worker`。开发用 console 会在服务端控制台显示验证码。执行 `uv run pytest -q` 使用临时数据库和模拟发信。迁移后用 `uv run alembic check` 检查漂移。

## Compose

设置 .env 后执行 `docker compose up -d --build`，再用 `docker compose exec api python -m app.cli` 初始化。Compose 覆盖 DATABASE_URL，共享本地 data-volume 目录。API 单进程先迁移，再接受请求，健康检查通过后启动 worker 和 Caddy。worker 每分钟写入 app_meta.heartbeat，上海时间每日 03:00 清理过期验证码与超期记录。

默认仅本机 HTTP 调试。公网部署必须设置 BIND_IP、API_DOMAIN 域名、ENVIRONMENT=production、ADMIN_EMAIL、ADMIN_ALLOW_IPS、随机 JWT_SECRET 和 BACKUP_PASSPHRASE，使用 resend 或 smtp 并配置对应凭据和 MAIL_FROM。SMTP 使用 465 SMTPS。只开放 Caddy，管理路径按实际来源 IP 白名单限制，禁止公开映射 8000。变更 Compose 子网需同步修改 API 信任的 Caddy 地址。域名由 Caddy 自动申请 HTTPS。异地备份留待后续批次。

令牌桶限流为单进程，账号锁定与发码配额保存在 SQLite。JWT_SECRET 轮换会使所有令牌、旧邀请码及验证码失效。仅用本地文件系统承载 WAL，备份用 SQLite 在线备份接口。

## Batch 2 采集与核验

升级前备份数据库，运行 alembic upgrade head 应到 0003。启动时写入品类、SPU、来源和人工库版本。SPU 数字 ID 及 key 在 Git 中固定，移除后归档，不得复用。调整 YAML 或 JSON 后重建镜像并重启两个进程。

默认 COLLECTOR_ENABLED=false。仅在核实公开访问权限和授权范围后启用。每个部署运行一个 worker。后台手动采集返回成功表示已排队，约 15 秒轮询一次，状态查看 /v1/admin/collector-runs。熔断后每天探活，恢复后回原计划。

| 来源 | 配置与口径 |
|---|---|
| AI价网 | AIPRICE_LOWEST_URL 和 AIPRICE_OFFICIAL_URL 默认使用 [卡网最低价](https://raw.githubusercontent.com/AIprice-club/aiprice/main/data/kawang-lowest.json) 与 [官方地区价](https://raw.githubusercontent.com/AIprice-club/aiprice/main/data/official-price.json)。两项可单独覆盖，显式均留空时关闭。数据署名 AI价网 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，执行白名单筛选、整数分换算与统计。 |
| LiteLLM | 仅读 [模型价格表](https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json)，不引入项目代码。 |
| models.dev | [公开模型目录](https://models.dev/api.json)，MIT，核查时间见来源 last_ok_at。双源独立保存，差异见管理采集记录。美元每百万 token 价保留原币，缺少人民币依据时折扣与人民币参照为空。 |
| New API | NEW_API_BASE 填受信任的公开 HTTPS 站点根地址，仅读 status 与 pricing。 |
| Sub2API | SUB2API_PRICING_URL 填公开 JSON 完整地址，支持携带模型、分组和充值倍率的定价行。仅含绝对单价的站点不做倍率推断。 |

中转示例默认关闭。禁止填入带凭证的 URL。采集测试使用 tests/fixtures 下的合成数据和 MockTransport。AI价网两个测试文件节选自 2026-12-13 的公开快照，来源 [AI价网](https://aiprice.club/)（CC BY 4.0），仅删减条目并调整 count。云端已核验 AI价网和 LiteLLM 文件。models.dev 及用户配置的中转站上线前须用获准的真实公开样本复核映射。未配置可用报价源时默认推荐列表为空。

学生库 checked_at 为 Unix 秒。0 表示尚无实查记录，已有日期仅沿用客户端样本。未核验条目统一为 unverified 且 stale=true，不能视作当前可领承诺。维护者复核后更新日期、状态和版本。过维护周期的条目重新提示待复核。

## Batch 3 信任分级与来源配置

原始记录保留来源标记。只有 T1/T2 非 `reference` 的合格报价可参与最低价和统计。游客价标记 `guest_display`，不是登录、专属会员或结算价。T3–T5 仅供参考；重新同步目录不会把已降至参考级的来源提升回榜单。部分源只写基准库，并不产生商品报价。

所有新源均受 `COLLECTOR_ENABLED` 总开关控制。启用的地址范例见 .env.example；默认停用的来源保留历史记录，但不调度。不得在 URL 中填写查询串、凭证、片段。额外公开查询参数通过 `COLLECTOR_PARAMS` 按 source key 提供，如 `{"sinan":{"region":"cn"}}`，值为字符串，不得填密钥。除 KKAM 与星芒芒的公开目录查询使用固定表单 POST 外，采集只发起公开 GET，均不跟随重定向。

| 来源 | 配置、样本与口径 |
|---|---|
| Frankfurter | FRANKFURTER_URL 默认 https://api.frankfurter.dev/v1/latest，固定请求 base=USD、symbols=CNY；已显式配置旧 .app 地址的部署须更新 .env；汇率、发布日（UTC Unix 秒）写入 app_meta.usd_cny_rate、usd_cny_date，同时更新已有美元基准。缺失、超过 7 日或未来的汇率不参与折算；API 以未舍入的每百万 token 美元输入单价折算后按分四舍五入。来源降级后的新观测仅写 reference_usd_cny_*，此前已采信的汇率按原有效期自然过期。 |
| OpenRouter | OPENROUTER_URL；prompt 每 token 美元价换算至百万 token，与 LiteLLM 和 models.dev 对齐。模型差异在管理采集记录 deviations 中。 |
| Sinan Compute、MofCloud | SINAN_URL、MOFCLOUD_URL；JSON/CSV，当前白名单仅 A100 80GB 单卡小时，币种及单位须明确。 |
| Steam、CheapShark | STEAM_URL、CHEAPSHARK_URL；使用 Steam AppID 白名单，首个 SPU 为 Hades 标准版。Steam 国区 final 已是分；CheapShark 限 Steam 商店，美国区换算作变体，不混排。 |
| Quova | QUOVA_URL 默认留空停用；原适配器仅识别公开 SSR 页面明确标识官方旗舰店或官方直营、可确认单月规格的爱奇艺、腾讯视频、百度网盘、B 站价格，仅作官方锚点。 |
| 水獭、TokenPrice | OTTER_URL、OTTER_GITHUB_URL、TOKENPRICE_URL；每日各一轮，仅作 T4 校验。支持含明确每百万输入美元单价的 llms.txt 文本行、Markdown 表格及同步后的 CSV/JSON。文本中的链接不会触发新请求。 |
| 会员游客价 | KBB_URL、KBB_MINGYANG_URL、KBB_6CDK_URL 默认留空停用，仅 KBB_XMANG_URL 在 KBB 组默认启用；KKAM_URL、KKAM_TYSQU_URL、CCCSUP_URL、DAYU_URL 分别只接受 vip.kkam.cn、tysqu.com、vip.cccsup.com、vip.dayu22.cn。按站点每日一轮（上海自然日，含管理员触发），同站请求间隔至少 5 秒，含重试最多 50 次。403/429 不重试，当次熔断，最早 24 小时后探活。 |

KKAM 使用 `KKAM_URL=https://vip.kkam.cn/inside/getGoods`，也可填写该站 HTTPS 根地址。仅向上述目录发送 `application/x-www-form-urlencoded` 查询，固定 `NowPage=1&EveryPage=20&keyWord=关键词`，不读取 `COLLECTOR_PARAMS` 的额外字段。16 个关键词各取首页，空列表继续，按 Gid（缺失时 GoodsNo）去重，含重试最多 25 次。只使用公开售价 SalePrice，不采信 StockPrice。tysqu.com 与主站共用目录，默认停用；要切换备用站，先清空 KKAM_URL，再设置 `KKAM_TYSQU_URL=https://tysqu.com/inside/getGoods`。两者均设置时只启用主站，两站共享每日一轮预算。管理端采集记录的 `freshness` 包含 `fetched`（去重后的有效商品条目数）、`matched`（入库匹配数）及 `unmatched_top`（最多 10 个预先允许的未匹配标题词，不记录原始标题）。

星芒芒使用 `KBB_XMANG_URL=https://xmang.cc/inside/getGoods`，复用 KKAM 的免登表单格式、首屏搜索和合并去重。关键词限定为百度网盘、夸克、阿里云盘、迅雷、WPS、哔哩哔哩、爱奇艺、腾讯视频和优酷，不发 GPT 等 AI 搜索词。升级补差、短期卡和共享号不参与普通月卡排名。

其他会员 URL 应指向匿名 GET 即可返回商品卡片或商品列表 JSON 的页面。HTTP 200 的 SPA 外壳不是商品接口；无公开商品内容时记录采集失败，不猜测 AJAX 请求、不尝试登录或绕过验证。

离线测试使用 tests/fixtures/batch3 中的样本与 httpx.MockTransport，不验证线上可访问性。若实际公开格式与样本不同，应补充脱敏夹具并复测，不猜测币种、库存、会员有效期或登录后价格。

## 合并前交叉审查

- 对照方案第 3、4 节检查初始迁移、下发字段、隐私与预留路由。
- 核验计价四过滤、倍率阈值与上海自然日统计。
- 检查邀请码并发消耗、验证码错误语义、撤销令牌、访问隔离、日志脱敏、代理信任与管理白名单。
- Server CI 成功且交叉审查通过后方可快进 main。此批不发布 Android 标签。

### Azure 采集排查

现有 Azure 等部署的 .env 若仍显式配置 QUOVA_URL、KBB_URL、KBB_MINGYANG_URL 或 KBB_6CDK_URL，旧值会覆盖新版默认值。明确置空或删除这四项后再重建 API 和 worker；不删除来源行或历史报价。

升级时检查已有 .env 的 FRANKFURTER_URL，将旧地址改为 `https://api.frankfurter.dev/v1/latest`，再重建 API 和 worker。程序不跟随重定向。Steam、CheapShark 和水獭的参考路径见 .env.example。Sinan Compute、MofCloud 与 TokenPrice 的夹具只描述数据结构，未提供可核验的完整数据路径，确认前请保持空值。

- 会员目录解析失败时，管理员可在采集记录的 error_summary 查看 html_no_cards、json_no_list、invalid_payload、no_matching_products 或 access_restricted。shape 仅保留开头 120 字符内的常见 HTML 标签名或 JSON 标点。受限页面不记录内容。sources.last_error 仍为短错误类型或 HTTP 状态。
- AI价网的 freshness.quote_counts 统计本轮报价，不含官方锚点。matched 是归一化后的不同报价数，rankable 是经过信任与价格校验的可排榜数。其余字段按原因计数，未出现代表零。凭据或共享账号不会进入推荐。公开快照中的 GPT Plus 为 11.50 元，低于 104 元锚点的 30%，计入 below_anchor。Cursor 缺少 Pro 规格，计入 unmatched。两种人民币字段均按元转分，无需美元汇率。
