# 简比价服务端

Python 3.12。唯一契约见 [OpenAPI](../docs/openapi.yaml)，本批实现标有 `x-batch: 1` 的 13 个操作。目录、行情、学生优惠和个人台账等业务接口供后续批次实现，尚未接入采集源。计价只接受同一 SPU 的报价，历史输入必须是已通过过滤的变化点。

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

默认仅本机 HTTP 调试。公网部署必须设置 BIND_IP、API_DOMAIN 域名、ENVIRONMENT=production、ADMIN_EMAIL、ADMIN_ALLOW_IPS、随机 JWT_SECRET 和 BACKUP_PASSPHRASE，使用 resend 或 smtp 并配置对应凭据和 MAIL_FROM。SMTP 使用 465 SMTPS。只开放 Caddy，管理路径按实际来源 IP 白名单限制，禁止公开映射 8000。变更 Compose 子网需同步修改 API 信任的 Caddy 地址。域名由 Caddy 自动申请 HTTPS。未实现异地备份与采集调度。

令牌桶限流为单进程，账号锁定与发码配额保存在 SQLite。JWT_SECRET 轮换会使所有令牌、旧邀请码及验证码失效。仅用本地文件系统承载 WAL，备份用 SQLite 在线备份接口。

## 合并前交叉审查

- 对照方案第 3、4 节检查初始迁移、下发字段、隐私与预留路由。
- 核验计价四过滤、倍率阈值与上海自然日统计。
- 检查邀请码并发消耗、验证码错误语义、撤销令牌、访问隔离、日志脱敏、代理信任与管理白名单。
- Server CI 成功且交叉审查通过后方可快进 main。此批不发布 Android 标签。
