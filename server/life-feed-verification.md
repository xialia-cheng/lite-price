# 公开生活优惠订阅源核验

2026-12-16 UTC 公网匿名 GET 均得 HTTP 200 XML。下表为当天取得的原文，通过真实采集、SQLite 存储及 FastAPI 接口离线回放的结果（回放时间 2026-12-16T10:45:22+00:00）。仅记录统计，不提交原文和用户信息。既有线报酷、V2EX free 不计入新增。

| 订阅入口 | XML 字节数 | 安全过滤及命中去重后 | 时效内入库 | 回放状态 |
|---|---:|---:|---:|---|
| [V2EX 好物](https://www.v2ex.com/feed/deals.xml) | 56798 | 17 | 3 | healthy |
| [V2EX 分享](https://www.v2ex.com/feed/share.xml) | 89344 | 0 | 0 | healthy |
| [少数派](https://sspai.com/feed) | 6232 | 0 | 0 | healthy |
| [小众软件](https://www.appinn.com/feed/) | 110468 | 0 | 0 | healthy |
| [异次元软件世界](https://feed.iplaysoft.com/) | 106771 | 1 | 0 | healthy |
| [果核剥壳](https://www.ghxi.com/feed) | 29454 | 0 | 0 | healthy |
| [IT之家](https://www.ithome.com/rss/) | 197458 | 0 | 0 | healthy |
| [爱范儿](https://www.ifanr.com/feed) | 483022 | 0 | 0 | healthy |
| [线报局](https://www.xianbaoju.com/rss.xml) | 121147 | 9 | 9 | healthy |
| [科技喵仔](https://www.kejimiaozai.com/feed/) | 295561 | 5 | 5 | healthy |

本次 10 个新入口中，4 个频道的标题命中，3 个频道有未过期优惠。共 32 条安全命中，17 条在有效期内；鉴权读取 /v1/life-deals 返回 200 和 17 条。可访问订阅源不代表每轮都有新优惠。内容来自公开标题，不是已核验成交价；T4 引用不参与商品比价。

- 每个 XML 频道一轮只读一个固定地址，不附关键词、不翻页，429/5xx 留待下一轮。仅将非空关键词送往线报酷已有搜索接口；无请求访问 /api/v1/shenghuo。严禁跟随重定向、跨域链接和嵌入广告。每源 URL 可在环境变量里设为空禁用。
- XML 只接受 UTF-8、至多 1 MiB，禁用 DTD/实体声明；处理前 50 条。仅保留站点白名单内的详情地址、标题和日期。标题经 NFKC、风险词和本地优惠关键词检查。去重按原文地址；旧文重抓不能延长至超过发布时间 7 日，快照最长 2 日。
- [什么值得买订阅中心](https://www.smzdm.com/dingyue) 可读，但好价精选 HTTPS 返回 403，发现和资讯为 202 HTML，社区为 200 HTML，非可直接解析的有效 XML；未找到可单独核实的数码、食品生鲜、日百公开 RSS。未注册这些入口，也未用第三方代理或猜测链接补数。
