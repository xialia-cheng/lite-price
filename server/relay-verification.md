# 中转定价源核验 · 2026-12-16 UTC

候选来自 [Claws-ZH 公开导航](https://github.com/Claws-ZH/awesome-ai-api/blob/master/data/_leaderboard.zh.md) 与 [API Ranking 公开清单](https://github.com/apiranking/awesome-api-relay)。只对公开报价做匿名 HTTPS GET，不跟随重定向，不调用推理或充值接口。

本次核验 107 个新候选，新增 32 个 New API 和 1 个 Sub2API。以下为一次读取的结果，不代表长期可用率、模型质量或实际结算价。

New API 的 `/api/pricing` 和 `/api/status` 均须返回 HTTP 200 JSON，且 `relay_prices` 可解析。Sub2API 的 `/api/public/transit/v1/snapshot` 须返回 HTTP 200 JSON，且通过 `transit_snapshot` 的协议和计费方向检查。下表计数为输入、输出价格均为正的模型与分组报价行数，不等于去重模型数或上榜数量。New API 的计数按 pricing 首次解析，不依赖状态页的充值倍率；未核验的倍率不进入精选榜。

| 协议 | 公开定价 | 请求开始时间 (UTC) | 正价行数 |
| --- | --- | --- | ---: |
| New API | [aiberm.com](https://aiberm.com/api/pricing) | 10:33:39 | 154 |
| New API | [aimoniker.top](https://aimoniker.top/api/pricing) | 10:35:48 | 169 |
| New API | [api.aipaibox.com](https://api.aipaibox.com/api/pricing) | 10:33:39 | 156 |
| New API | [api.bianxieai.com](https://api.bianxieai.com/api/pricing) | 10:33:40 | 328 |
| New API | [api.dxlingxiapi.top](https://api.dxlingxiapi.top/api/pricing) | 10:35:33 | 41 |
| New API | [api.ekan8.com](https://api.ekan8.com/api/pricing) | 10:34:25 | 13 |
| New API | [api.gemai.cc](https://api.gemai.cc/api/pricing) | 10:34:22 | 67 |
| New API | [api.ikuncode.cc](https://api.ikuncode.cc/api/pricing) | 10:34:32 | 77 |
| New API | [api.nekoapi.com](https://api.nekoapi.com/api/pricing) | 10:34:21 | 104 |
| New API | [apirouter.ai](https://apirouter.ai/api/pricing) | 10:34:28 | 16 |
| New API | [blankapi.com](https://blankapi.com/api/pricing) | 10:35:37 | 41 |
| New API | [buzzai.cc](https://buzzai.cc/api/pricing) | 10:33:21 | 21 |
| New API | [doro.lol](https://doro.lol/api/pricing) | 10:33:39 | 50 |
| New API | [fushengyunsuan.cn](https://fushengyunsuan.cn/api/pricing) | 10:35:47 | 49 |
| New API | [go.sbgpt.site](https://go.sbgpt.site/api/pricing) | 10:33:53 | 1509 |
| New API | [gpt-agent.cc](https://gpt-agent.cc/api/pricing) | 10:35:47 | 242 |
| New API | [kiosapi.com](https://kiosapi.com/api/pricing) | 10:35:08 | 2 |
| New API | [meow61.my](https://meow61.my/api/pricing) | 10:35:02 | 35 |
| New API | [new.yunai.link](https://new.yunai.link/api/pricing) | 10:34:23 | 198 |
| New API | [newapi.youkies.space](https://newapi.youkies.space/api/pricing) | 10:36:05 | 54 |
| New API | [nowcoding.ai](https://nowcoding.ai/api/pricing) | 10:35:27 | 106 |
| New API | [onetoken.one](https://onetoken.one/api/pricing) | 10:34:41 | 153 |
| New API | [poloai.top](https://poloai.top/api/pricing) | 10:34:55 | 1131 |
| New API | [qianxing.pro](https://qianxing.pro/api/pricing) | 10:35:00 | 34 |
| New API | [seedance.nz](https://seedance.nz/api/pricing) | 10:35:35 | 152 |
| New API | [sparkcode.top](https://sparkcode.top/api/pricing) | 10:34:24 | 5 |
| New API | [switchbase.vip](https://switchbase.vip/api/pricing) | 10:34:58 | 40 |
| New API | [unifiedapi.cloud](https://unifiedapi.cloud/api/pricing) | 10:34:36 | 163 |
| New API | [www.duckcoding.ai](https://www.duckcoding.ai/api/pricing) | 10:34:32 | 71 |
| New API | [www.ggwk1.online](https://www.ggwk1.online/api/pricing) | 10:33:42 | 498 |
| New API | [xeduapi.com](https://xeduapi.com/api/pricing) | 10:34:33 | 4 |
| New API | [zerocode.sbs](https://zerocode.sbs/api/pricing) | 10:34:30 | 38 |
| Sub2API | [xingyi888.com](https://xingyi888.com/api/public/transit/v1/snapshot) | 10:35:42 | 183 |

## 从内置列表移除

- `sudocode.chat`：`/api/pricing` 返回 200，但 `/api/status` 返回 403，按原有访问限制停用。
- `api.franklybuilds.com`：`/api/pricing` 返回 200 JSON，现有解析器没有提取到可用报价；不把空列表当作成功。
- `aliuapi.top`：快照返回 307，不跟随跳转。

保留历史数据与来源 ID。若显式设置过 `NEW_API_BASES`、`SUB2API_BASES`，环境变量会覆盖内置列表；要采用新版默认值请移除对应覆盖项，不能将其设为空字符串。旧单站配置仍单独生效。
