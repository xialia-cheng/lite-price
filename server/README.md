# 简比价服务端

Python 3.12。唯一契约见 [OpenAPI](../docs/openapi.yaml)，包含 Batch 1 与 Batch 2 的操作。计价只接受同一 SPU 的报价，历史输入必须是已通过过滤的变化点。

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

升级前备份数据库，运行 alembic upgrade head 应到 0007。启动时写入品类、SPU、来源和人工库版本。SPU 数字 ID 及 key 在 Git 中固定，移除后归档，不得复用。调整 YAML 或 JSON 后重建镜像并重启两个进程。

注册需先向 `POST /v1/auth/register-code` 提交邮箱和有效邀请码，收取六位邮件验证码；再向 `POST /v1/auth/register` 同时提交邮箱、密码、邀请码和字符串 `verification_code`（保留前导零）。发码不预留邀请码名额，仅在注册成功时消耗。验证码 10 分钟有效，重发作废旧码，连续输错 5 次作废。发码间隔 60 秒，每邮箱每日限 5 次（北京时间），每 IP 每小时限 10 次。旧客户端需更新后方可注册；已有账号的登录请求不变。

默认 COLLECTOR_ENABLED=false。仅在核实公开访问权限和授权范围后启用。每个部署运行一个 worker。后台手动采集返回成功表示已排队，约 15 秒轮询一次，状态查看 /v1/admin/collector-runs。熔断后每天探活，恢复后回原计划。

| 来源 | 配置与口径 |
|---|---|
| AI价网 | AIPRICE_LOWEST_URL 和 AIPRICE_OFFICIAL_URL 默认使用 [卡网最低价](https://raw.githubusercontent.com/AIprice-club/aiprice/main/data/kawang-lowest.json) 与 [官方地区价](https://raw.githubusercontent.com/AIprice-club/aiprice/main/data/official-price.json)。两项可单独覆盖，显式均留空时关闭。两份现行文件均署名 [AI价网](https://aiprice.club/)，声明 [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)；本站做筛选、整数分换算与统计。启用或变更用途前按[上游许可说明](https://github.com/AIprice-club/aiprice#readme)核对用途；商业比价、店铺定价、引流等须另获书面授权。不能确认许可覆盖时不要启用；已有配置和旧样本不是授权证明。 |
| LiteLLM | 仅读 [模型价格表](https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json)，不引入项目代码。 |
| models.dev | [公开模型目录](https://models.dev/api.json)，MIT，核查时间见来源 last_ok_at。双源独立保存，差异见管理采集记录。美元每百万 token 价保留原币，缺少人民币依据时折扣与人民币参照为空。 |
| New API | NEW_API_BASE 填受信任的公开 HTTPS 站点根地址，仅读 status 与 pricing。 |
| Sub2API | SUB2API_PRICING_URL 填公开 JSON 完整地址，支持携带模型、分组和充值倍率的定价行。仅含绝对单价的站点不做倍率推断。 |

**AI价网采集诊断**：管理员的 `/v1/admin/collector-runs` 中，`freshness.feeds.kawang` 和 `freshness.feeds.official` 分列数据。只列已配置的分支；`published_at` 是各自源文件带时区的 `updated_at`（Unix 秒），不以拉取时间续期。缺失、无时区或未来的时间不可入库。`fetched/matched` 是本轮原始行数/接纳行数，不等于库存。卡网 `fresh/total` 是近 30 天内核验的库存中未过期/全部报价，48 小时边界即过期；官方地区价单列七天内有效的参考锚点/该源现存官方价格记录，不进入访客报价分母。两者都不是推荐条数。`state=upstream_stale` 表示文件时间已超各自窗口；`no_matching` 表示源文件新鲜但未接纳行；解析或请求失败标为 `error`，保留整轮原子写入：`not_committed/not_attempted` 不表示对方零匹配。失败时未知分项不报零。旧记录没有分项，不能从混合计数还原。

中转示例默认关闭。禁止填入带凭证的 URL。采集测试使用 tests/fixtures 下的合成数据和 MockTransport。AI价网两个测试文件节选自 2026-12-13 的公开快照，来源 [AI价网](https://aiprice.club/)（保留当时文件头的 CC BY 4.0 声明，不代表现在的许可），仅删减条目并调整 count。云端已核验 AI价网和 LiteLLM 文件。models.dev 及用户配置的中转站上线前须用获准的真实公开样本复核映射。未配置可用报价源时默认推荐列表为空。

学生库 checked_at 为 Unix 秒。0 表示尚无实查记录，已有日期仅沿用客户端样本。未核验条目统一为 unverified 且 stale=true，不能视作当前可领承诺。维护者复核后更新日期、状态和版本。过维护周期的条目重新提示待复核。

## Batch 3 信任分级与来源配置

原始记录保留来源标记。只有 T1/T2 非 `reference` 的合格报价可参与最低价和统计。游客价标记 `guest_display`，不是登录、专属会员或结算价。T3–T5 仅供参考；重新同步目录不会把已降至参考级的来源提升回榜单。部分源只写基准库，并不产生商品报价。

所有新源均受 `COLLECTOR_ENABLED` 总开关控制。启用的地址范例见 .env.example；默认停用的来源保留历史记录，但不调度。不得在 URL 中填写查询串、凭证、片段。额外公开查询参数通过 `COLLECTOR_PARAMS` 按 source key 提供，如 `{"sinan":{"region":"cn"}}`，值为字符串，不得填密钥。除 KKAM 与星芒芒的公开目录查询使用固定表单 POST 外，采集只发起公开 GET，均不跟随重定向。

| 来源 | 配置、样本与口径 |
|---|---|
| Frankfurter | FRANKFURTER_URL 默认 https://api.frankfurter.dev/v1/latest，固定请求 base=USD、symbols=CNY；已显式配置旧 .app 地址的部署须更新 .env；汇率、发布日（UTC Unix 秒）写入 app_meta.usd_cny_rate、usd_cny_date，同时更新已有美元基准。缺失、超过 7 日或未来的汇率不参与折算；API 以未舍入的每百万 token 美元输入单价折算后按分四舍五入。来源降级后的新观测仅写 reference_usd_cny_*，此前已采信的汇率按原有效期自然过期。 |
| OpenRouter | OPENROUTER_URL；prompt 每 token 美元价换算至百万 token，与 LiteLLM 和 models.dev 对齐。模型差异在管理采集记录 deviations 中。 |
| Sinan Compute、MofCloud、United Compute | SINAN_URL 为每小时更新的模型与中转参考。MOFCLOUD_URL、UNITED_COMPUTE_URL 为单卡小时价，按显存与型号匹配 7 种规格，不把 Spot 混入按需价。 |
| Steam、CheapShark | STEAM_URL、CHEAPSHARK_URL；52 个 Steam AppID 白名单。Steam 国区批量查询，final 已是分；CheapShark 每天一页，限 Steam 商店按 DealRating 排序的前 60 条，逐行按 AppID 匹配。美区换算作变体，不混排。 |
| Porkbun | PORKBUN_URL；5 种普通域名，注册与续费分开，按公开年价，不套用优惠码，不检查具体名称。 |
| 水獭、TokenPrice | OTTER_URL、OTTER_GITHUB_URL、TOKENPRICE_URL；每日各一轮，仅作 T4 参考。TokenPrice 只读 GPT Markdown 中人民币/百万词元表，按北京时间判断新鲜度；不访问文中链接。 |
| 会员游客价 | KBB_XMANG_URL、KKAM_URL 分别只接受 xmang.cc、vip.kkam.cn。按站点每日一轮（上海自然日，含管理员触发），同站请求间隔至少 5 秒，含重试最多 50 次。403/429 不重试，当次熔断，最早 24 小时后探活。 |

KKAM 使用 `KKAM_URL=https://vip.kkam.cn/inside/getGoods`，也可填写该站 HTTPS 根地址。仅向上述目录发送 `application/x-www-form-urlencoded` 查询，固定 `NowPage=1&EveryPage=20&keyWord=关键词`，不读取 `COLLECTOR_PARAMS` 的额外字段。15 个日常关键词各取首页，空列表继续，按 Gid（缺失时 GoodsNo）去重，含重试最多 25 次。只使用公开售价 SalePrice，不采信 StockPrice。管理端采集记录的 `freshness` 包含 `fetched`（去重后的有效商品条目数）、`matched`（入库匹配数）及 `unmatched_top`（最多 10 个预先允许的未匹配标题词，不记录原始标题）。

星芒芒使用 `KBB_XMANG_URL=https://xmang.cc/inside/getGoods`，复用 KKAM 的免登表单格式、首屏搜索和合并去重。关键词限定为百度网盘、夸克、阿里云盘、迅雷、WPS、哔哩哔哩、爱奇艺、腾讯视频、优酷、芒果、QQ音乐、网易云、365、京东和 88VIP，不发 GPT 等 AI 搜索词。KKAM 与 DIY 使用同组日常词，AI 专项使用 GPT、Claude、Gemini、Grok、Cursor、Perplexity、Midjourney、Notion 8 词。开始下一次搜索前预留完整的重试预算。升级补差、短期卡和共享号不参与普通月卡排名。

DIY 的 CCCSUP、Dayu、WYHAO68、Yike 默认 URL 为各自 HTTPS 域名的 `/front/goods/goods_list`。各站独立配置 `*_SIGN_KEY`，缺失时不发请求并熔断；旧配置里的空 URL 会覆盖默认值，需要启用时改为新地址或删除空值。用空 URL 关闭不需要的站点。仅固定非空关键词、首页 GET；429/5xx 有界退避，403 不重试。见 [协议核对记录](diy-protocol.md)。

其他会员 URL 应指向匿名 GET 即可返回商品卡片或商品列表 JSON 的页面。HTTP 200 的 SPA 外壳不是商品接口；无公开商品内容时记录采集失败，不猜测 AJAX 请求、不尝试登录或绕过验证。

离线测试使用 tests/fixtures/batch3 中的样本与 httpx.MockTransport，不验证线上可访问性。若实际公开格式与样本不同，应补充脱敏夹具并复测，不猜测币种、库存、会员有效期或登录后价格。

[全部来源的配置、第二梯队验收和 SPU 清单](source-integration.md)

## 生活优惠快照

登录后调用 `GET /v1/life-deals`，响应为 `{items: [...]}`，按发布时间（Unix 秒）降序排列。支持私有 ETag / 304；查询只读本地库，不触发外部请求。来源为 T4 参考线索，不写入商品报价、不参与推荐。访问链接只指向来源站内文章或讨论，优惠是否仍有效以原文为准。

- `XIANBAO_URL=https://new.xianbao.fun/api/v1/meta` 使用[线报酷公开 API](https://new.xianbao.fun/docs/api)，核验能力表后读取好单频道首屏和「外卖、话费、充值、网盘、视频会员、京东、淘宝、优惠券、云盘、VPS、会员」各自的搜索第一页，每次最多 20 条。同站间隔至少 5 秒，含重试最多 50 次，剩余预算不足完整重试时跳过末尾的泛词。无 `/shenghuo` 和正文抓取。要改用 RSS 2.0，将同一变量设置为 `https://new.xianbao.fun/feed.php`，两种模式共用当日额度。
- `V2EX_FREE_URL=https://www.v2ex.com/feed/free.xml` 使用 [V2EX 免费赠送节点的 Atom 订阅](https://www.v2ex.com/feed/free.xml)。

启用总开关后默认使用上述 API 与 Atom；不需要的地址留空。每站上海自然日限一轮，包含手动和失败尝试。沿用统一 5 秒间隔、50 次请求上限与限流退避，不接收额外采集参数。首次无数据返回空数组。仅保存一周内、通过风险过滤的标题、原文地址和发布时间，成功后整体替换本源快照；失败保留未过期记录，最迟采集后 48 小时停止展示。停用来源不再展示。

## 合并前交叉审查

- 对照方案第 3、4 节检查初始迁移、下发字段、隐私与预留路由。
- 核验计价四过滤、倍率阈值与上海自然日统计。
- 检查邀请码并发消耗、验证码错误语义、撤销令牌、访问隔离、日志脱敏、代理信任与管理白名单。
- Server CI 成功且交叉审查通过后方可快进 main。此批不发布 Android 标签。

### Azure 采集排查

Quova、KBB、KBB Mingyang、KBB 6CDK、KKAM Tysqu 已退役。对应旧环境变量不再使用，不再调度，也不出现在来源面板中；保留来源 ID 和历史记录。


升级时检查已有 .env 的 FRANKFURTER_URL，将旧地址改为 `https://api.frankfurter.dev/v1/latest`。程序不跟随重定向。各公开路径见 .env.example。旧版 CCCSUP_URL、DAYU_URL 或 TOKENPRICE_URL 不符合当前协议时，API 和 worker 仍能启动；该源显示 degraded、跳过调度并记录 invalid_source_url，按示例更正后重启。

- 会员目录解析失败时，管理员可在采集记录的 error_summary 查看 html_no_cards、json_no_list、invalid_payload、no_matching_products 或 access_restricted。shape 仅保留开头 120 字符内的常见 HTML 标签名或 JSON 标点。受限页面不记录内容。sources.last_error 仍为短错误类型或 HTTP 状态。
- AI价网的 freshness.quote_counts 统计本轮报价，不含官方锚点。matched 是归一化后的不同报价数，rankable 是经过信任与价格校验的可排榜数。其余字段按原因计数，未出现代表零。凭据或共享账号不会进入推荐。公开快照中的 GPT Plus 为 11.50 元，低于 104 元锚点的 30%，计入 below_anchor。Cursor 缺少 Pro 规格，计入 unmatched。两种人民币字段均按元转分，无需美元汇率。


## Worker 影子审校（可选，0007）

默认关闭。只在升级到唯一 head 0007 且确认允许外部模型处理脱敏标题后，按 .env.example 配置 AI_REVIEW_ENABLED=true、AI_SHADOW_ENABLED=true、AI_API_BASE（公网 HTTPS 根路径）、AI_MODEL 和 AI_API_KEY，并重启 worker。模型需支持 /chat/completions 严格 JSON Schema。密钥仅从运行环境注入，不写入 URL、日志、代码或采集参数。

- **行为变化**：仅保留原有 AI_REVIEW_ENABLED=true 时，旧自动归并与生活优惠审查按原样继续，不启用新队列，也不会外发新范围的标题。确认新增范围并明确启用双开关后，旧任务暂停，定时任务仅运行影子审校，二者互斥。若要停止所有外部调用，请关闭 AI_REVIEW_ENABLED；仅关闭 AI_SHADOW_ENABLED 则会恢复旧任务。只评估启用源的 unmatched 和有效的 delivery_unknown 样本。每分钟最多一批，批量默认 20、超时默认 15 秒。仅外发脱敏公开标题、范围与批内序号，不发送外链、身份、原响应或价格。无匹配原始证据的历史报价不凭 SPU 名代填。无效页按两个独立扫描游标继续向后，扫完回卷。
- **正式价格不受模型写入**：AI 只能提出建议。降级、删除既有风险组或不安全绿标都会触发规则否决。未知字段、越界置信度、官方身份及不一致档位一律不写入账本。ai_shadow_reviews.raw_response_json 只保留验证过的结构化建议，reasoning 由封闭枚举重建，不保存模型原文。每次核对来源、状态及观测版本；网络期间已变化的记录不写入。既有 review_quotes.promote 的冲突与 50% 漂移保护仍保留，影子任务不调用该路径。
- **风险信息**：新报价保留原币最小单位、换算日期及来源，不从人民币分二次换算。未找到允许的独立锚点时偏离百分比为空，T2 锚点不会标为官方 T1。旧版已被覆盖为“凭据类商品”的标题不可恢复，只有新入库和未被旧逻辑覆盖的记录可保留脱敏后的原貌。迁移对存量报价保守初始化 yellow / tier2，不据此切换线上排名；已审记录按完整标签数组回填，无需标签处于首位。
- **实采验收**：不按固定等待时长放行。记录同一部署、同一模型的一轮真实采集起止时间（UTC）、运行 ID 和来源，覆盖 aiprice 与主力卡网；核对 collector_runs 成功、当轮有新观测。完成一次 daily()，核实 unmatched_report:summary 的 generated_at 晚于本轮采集，并验证价格快照。只有日报、空队列或离线夹具均不算通过。
- **审校分母**：核对本轮 audit_log.action=ai_shadow_tick 的 detail（version、mock、status、sent、valid、vetoed、unavailable）和 ai_shadow_reviews。剔除 mock、过往轮次和无效回复，确认有效真实审校数 N > 0；以其中 AI 建议 green 或 tier1 的全部样本 G 为人工复核分母，包括规则已否决的样本。逐条回溯原始证据、确定性风险和否决结果。报告已复核数 / G（须 G > 0 且全部复核）、规则已拦截的误判数和高风险误放行数 / G（须为 0/G）。缺证、未复核、uncertain、未否决的橙红降级或未处置的 false_negative_high_risk 均不放行。无样本记为“证据不足”，不能写成 0%。
- **稳定性与启用**：对比上次同口径采集和审校的超时、失败次数与总请求数，核对告警和 incomplete 批次，确认未明显上升。证据完整且全部达标后，下一阶段才可切换主推白名单，影子任务本身不会修改路由。启用后前三天每天按同一 SPU、同规格对比 tier1 最低价变化，并核对 tier3 来源链接为空的记录数 / tier3 总数（有样本时应为 100%）；发现异常立即排查。每日清理超过 90 天的影子账本。
- **回滚**：先关闭 AI_SHADOW_ENABLED 与 AI_REVIEW_ENABLED 并重启 worker，确认无在途批次。若需回退结构，先备份并导出必要审计证据、停写，在支持原生 DROP COLUMN 的 SQLite（≥3.35）执行 alembic downgrade 0006 并恢复配套旧代码。该操作会移除风险列和影子账本，不会恢复历史被覆盖的标题。重新升级执行 alembic upgrade head 与 alembic check。
