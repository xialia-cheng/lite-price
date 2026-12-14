# 简比价服务端

Python 3.12。唯一契约见 [OpenAPI](../docs/openapi.yaml)，已接通 Batch 1 与 Batch 2 共 39 个操作。计价只接受同一 SPU 的报价，历史输入必须是已通过过滤的变化点。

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

升级前备份数据库，运行 alembic upgrade head 应到 0002。启动时写入品类、SPU、来源和人工库版本。SPU 数字 ID 及 key 在 Git 中固定，移除后归档，不得复用。调整 YAML 或 JSON 后重建镜像并重启两个进程。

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

## 合并前交叉审查

- 对照方案第 3、4 节检查初始迁移、下发字段、隐私与预留路由。
- 核验计价四过滤、倍率阈值与上海自然日统计。
- 检查邀请码并发消耗、验证码错误语义、撤销令牌、访问隔离、日志脱敏、代理信任与管理白名单。
- Server CI 成功且交叉审查通过后方可快进 main。此批不发布 Android 标签。
