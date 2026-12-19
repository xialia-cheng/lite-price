# 官方订阅基准核对

2026-12-16（北京时间），公开、未登录页面。17 个独立定价页，不等于 17 家不同公司。**15 页实取原始 HTML，回放得到 28 个精确规格**。其余为网页公开内容可核、此次直取未通过；下表的金额只作为核对记录和离线测试依据，运行时绝不回填。不含生产环境验证。

默认启用已实取的 15 页（仍受总开关 `COLLECTOR_ENABLED` 控制）。Midjourney 和 Perplexity 共 10 档仅通过公开页面核对，当前环境直接 GET 返回 403，默认关闭。仅在重新确认下列固定 URL 对普通访客可读后，才分别设置 `OFFICIAL_MIDJOURNEY_ENABLED=true`、`OFFICIAL_PERPLEXITY_ENABLED=true`；不接受自定义目标地址。

- “实取匹配”按读取到的页面原始 HTML 回放到 `collect → Adapter.read → catalogs.official_plans` 计数；目录采用同一 PR 第 6 路的 SPU。网络层用公开 GET 取样，未在生产执行调度任务。线上禁止跟随重定向、限频、仅接收 identity 编码。腾讯和百度取样由官方短链接定位到同应用的详情页；配置使用完整固定地址，若应用标题导致 slug 过期应重核，而非盲目跟随。
- 前八项为美元订阅价，Google 固定美区，ChatGPT 仅解析美元展示；微软中国与其后各项为人民币。**中国区 App Store 为各开发者 iOS 内购标价，不是 Android 或网页售价**。不解析评论、搜索摘要中的任意金额；内购列表只认精确 SKU 标签，同名不同金额拒绝该档。
- 键以 `-annual` 结尾为年付全额，`-recurring` 是连续包月，其余为月度标价。ChatGPT Business 标准席位按人，Pro 三档分列；Google AI Ultra 为入口套餐。过时档、首月促销、试用、年付折月价不替代月卡。USD 结算沿用现有汇率，缺失有效汇率时不产出人民币锚点。

| 署名 / 公开核对页 | 实取匹配 | 页面所列规格与原币金额 |
|---|---:|---|
| [OpenAI ChatGPT · Go / Plus](https://chatgpt.com/pricing/) | 2 | `chatgpt-go` 8、`chatgpt-plus` 20 |
| [OpenAI ChatGPT · Pro 分档](https://help.openai.com/en/articles/9793128-about-chatgpt-pro-tiers) | 3 | `chatgpt-pro-100` 100、`chatgpt-pro-200` 200、`chatgpt-pro-500` 500 |
| [OpenAI ChatGPT Business · 原 Team，标准席位/人](https://help.openai.com/en/articles/8792828-chatgpt-business-overview) | 1 | `chatgpt-team` 25 |
| [Anthropic Claude](https://claude.com/pricing) | 3 | `claude-pro` 20、`claude-max-5x` 100、`claude-ultra` 200 |
| [GitHub Copilot](https://docs.github.com/en/copilot/get-started/plans) | 3 | `github-copilot-pro` 10、`github-copilot-pro-plus` 39、`github-copilot-max` 100 |
| [Midjourney](https://docs.midjourney.com/hc/en-us/articles/27870484040333-Comparing-Midjourney-Plans) | 0（403） | `midjourney-basic` 10、`midjourney-standard` 30、`midjourney-pro` 60、`midjourney-mega` 120、`midjourney-basic-annual` 96、`midjourney-standard-annual` 288、`midjourney-pro-annual` 576、`midjourney-mega-annual` 1152 |
| [Google Gemini · Google AI Pro / Ultra 5x（12 月 17 日更新）](https://gemini.google/us/subscriptions/?hl=en) | 2 | `gemini-pro` 19.99、`gemini-ultra` 99.99 |
| [Perplexity](https://www.perplexity.ai/hub) | 0（403） | `perplexity-pro` 20、`perplexity-pro-annual` 200 |
| [微软中国 Microsoft 365](https://www.microsoft.com/zh-cn/microsoft-365/buy/compare-all-microsoft-365-products) | 4 | `microsoft-365` 39、`microsoft-365-annual` 398、`microsoft-365-family` 50、`microsoft-365-family-annual` 498 |
| [腾讯视频 · 中国区 App Store 内购](https://apps.apple.com/cn/app/腾讯视频-雪中悍刀行-独播/id458318329) | 1 | `tencent-video-recurring` 25 |
| [优酷 · 中国区 App Store 内购](https://apps.apple.com/cn/app/优酷视频-无声的回响-独播/id336141475) | 1 | `youku-recurring` 25 |
| [哔哩哔哩 · 中国区 App Store 内购](https://apps.apple.com/cn/app/哔哩哔哩-弹幕番剧直播高清视频/id736536022) | 1 | `bilibili-recurring` 15 |
| [芒果TV · 中国区 App Store 内购](https://apps.apple.com/cn/app/芒果tv/id629774477) | 1 | `mango-tv-vip-recurring` 22 |
| [QQ音乐 · 中国区 App Store 内购](https://apps.apple.com/cn/app/qq音乐-听我想听/id414603431) | 1 | `qq-music-green-deluxe-recurring` 15 |
| [网易云音乐 · 中国区 App Store 内购](https://apps.apple.com/cn/app/网易云音乐-数亿音乐畅听/id590338362) | 1 | `netease-cloud-black-vip-recurring` 15 |
| [百度网盘 · 中国区 App Store 内购](https://apps.apple.com/cn/app/百度网盘/id547166701) | 2 | `baidu-svip-recurring` 25、`baidu-svip` 40 |
| [金山办公 WPS · 中国区 App Store 内购](https://apps.apple.com/cn/app/wps-office-智能ai办公助手/id599852710) | 2 | `wps-premium` 28、`wps-premium-recurring` 21 |

## 2026-12-17 三个美区官方源复核

使用采集器的公开请求头，不登录、不跟随重定向、不执行脚本。下列三份 HTTP 200 原始 HTML 经本地 `collect()` 回放得到 6 档；不是生产节点实测，也不是写入采集器的备用价格。

- [Netflix US](https://help.netflix.com/en/node/24926)：仅匹配美元区列表的 Standard、Premium 月费，兼容冒号两侧空白差异；广告档、额外成员费不计。
- [ChatGPT](https://chatgpt.com/pricing/)：[Go 帮助页](https://help.openai.com/en/articles/11989085-what-is-chatgpt-go)指向定价页，[Plus 帮助页](https://help.openai.com/en/articles/6950777-what-is-chatgpt-plus)未同时列出 Go 月费。因此保留实时定价页，按档位解析，不绑定营销文案。
- [Google Gemini 美区订阅页](https://gemini.google/us/subscriptions/?hl=en)：原 [Google One](https://one.google.com/about/google-ai-plans/?gl=US&hl=en-US) 首屏静态月价可能为空，且套餐计算器并非所有版本均有。改用明确美区路径，另传 `hl=en`，只读套餐对比表中紧邻 Pro、Ultra 5x 的月费。目录 `gemini-ultra` 已绑定 `gemini-ultra-5x`，不收 20x 和未分档起售价。

## 未采为当前官方原价的项目

- [Cursor](https://cursor.com/pricing) 和 [Windsurf](https://windsurf.com/pricing) 已转到其他品牌；[Grok](https://grok.com/pricing) 现售档不等于旧 SuperGrok；Claude Ultra 不按 Max 20x 处理。
- [Notion](https://www.notion.com/en-us/pricing) Business 含 AI，但展示每席折月、年付切换，不把它当作单购 Notion AI 月卡；[Perplexity](https://www.perplexity.ai/enterprise/pricing) Max 页展示年付折月，不能直接作为月费。
- [爱奇艺](https://apps.apple.com/cn/app/id393765873) 与 [夸克](https://apps.apple.com/cn/app/id1160172628) 同名连续包月有多个金额，无法唯一判断档位。[京东 PLUS](https://dir.jd.com/guide/jd-geo-guide-jing-dong-plus-hui-yuan-chong-zhi-v1) 指南给的是参考价；[88VIP](https://www.alibabagroup.com/en-US/document-1491587545585156096) 为历史发布稿且有资格条件。不将这些值冒充当前常规原价。

## 2026-12-16 第二批扩充实测记录

在保持不跟随重定向、不猜测价格与不解析冲突 SKU 的前提下，本轮新增并实测 HTTP 200 通过 **5 个官网定价页** 与 **9 个中国区 App Store 内购页**（连同优酷新增 `月度VIP` 25 / `SVIP会员连续包月` 35）：

| 署名 / 公开核对页 | 实取匹配 | 页面所列规格与原币金额（2026-12-16 实测） |
|---|---:|---|
| [Microsoft 365 US](https://www.microsoft.com/en-us/microsoft-365/buy/compare-all-microsoft-365-products) | 4 | `microsoft-365` 9.99、`microsoft-365-annual` 99.99、`microsoft-365-family` 12.99、`microsoft-365-family-annual` 129.99 |
| [Apple Music 中国区](https://www.apple.com.cn/apple-music/) | 2 | `apple-music` RMB 12、`apple-music-family` RMB 20 |
| [Apple Music US](https://www.apple.com/apple-music/) | 2 | `apple-music` 11.99、`apple-music-family` 19.99 |
| [Spotify Premium US](https://www.spotify.com/us/premium/) | 2 | `spotify-individual` 12.99、`spotify-family` 21.99 |
| [Netflix US](https://help.netflix.com/en/node/24926) | 2 | `netflix-standard` 19.99、`netflix-premium` 26.99 |
| [阿里云盘 · 中国区 App Store](https://apps.apple.com/cn/app/%E9%98%BF%E9%87%8C%E4%BA%91%E7%9B%98/id1494661473) | 4 | `aliyun-vip-recurring` 16、`aliyun-vip` 22、`aliyun-svip` 30、`aliyun-svip-recurring` 35 |
| [迅雷 · 中国区 App Store](https://apps.apple.com/cn/app/%E8%BF%85%E9%9B%B7-%E9%AB%98%E9%80%9F%E4%BC%A0%E8%BE%93-%E7%BD%91%E7%9B%98-4k%E5%8E%9F%E7%94%BB/id1503466530) | 4 | `xunlei-vip-recurring` 15、`xunlei-vip` 18、`xunlei-svip-recurring` 30、`xunlei-svip` 40（跳过冲突的未分档连续包月） |
| [115生活 · 中国区 App Store](https://apps.apple.com/cn/app/115%E7%94%9F%E6%B4%BB/id1446829613) | 3 | `115-vip` 98、`115-vip-recurring` 98、`115-vip-annual` 555 |
| [酷狗音乐 · 中国区 App Store](https://apps.apple.com/cn/app/%E9%85%B7%E7%8B%97%E9%9F%B3%E4%B9%90-%E5%B0%B1%E6%98%AF%E6%AD%8C%E5%A4%9A/id472208016) | 2 | `kugou-deluxe-vip-recurring` 15、`kugou-deluxe-vip` 18 |
| [酷我音乐 · 中国区 App Store](https://apps.apple.com/cn/app/%E9%85%B7%E6%88%91%E9%9F%B3%E4%B9%90-%E5%A5%BD%E9%9F%B3%E8%B4%A8%E7%94%A8%E9%85%B7%E6%88%91/id588673713) | 1 | `kuwo-deluxe-vip-recurring` 15 |
| [喜马拉雅 · 中国区 App Store](https://apps.apple.com/cn/app/%E5%96%9C%E9%A9%AC%E6%8B%89%E9%9B%85-%E5%90%AC%E4%B9%A6%E7%A4%BE%E5%8C%BA-%E7%94%B5%E5%8F%B0%E6%9C%89%E5%A3%B0%E5%B0%8F%E8%AF%B4%E7%9B%B8%E5%A3%B0%E8%AF%84%E4%B9%A6/id876336838) | 2 | `ximalaya-vip-recurring` 20、`ximalaya-vip` 25 |
| [百度文库 · 中国区 App Store](https://apps.apple.com/cn/app/%E7%99%BE%E5%BA%A6%E6%96%87%E5%BA%93-%E5%85%A8%E8%83%BDai%E5%86%85%E5%AE%B9%E8%8E%B7%E5%8F%96%E5%8F%8A%E5%88%9B%E4%BD%9C/id426340811) | 2 | `baidu-wenku-vip-recurring` 18、`baidu-wenku-vip-annual` 98（跳过冲突的无限定连续包月） |
| [微信读书 · 中国区 App Store](https://apps.apple.com/cn/app/%E5%BE%AE%E4%BF%A1%E8%AF%BB%E4%B9%A6/id952059546) | 2 | `weread-vip` 30、`weread-vip-recurring` 19 |
| [知乎 · 中国区 App Store](https://apps.apple.com/cn/app/%E7%9F%A5%E4%B9%8E/id432274380) | 2 | `zhihu-yanxuan` 19、`zhihu-yanxuan-recurring` 19 |

同步扩充 `server/data/benchmarks/*.json` 美区 USD 月付官方基准矩阵至 **29 项**（新增 22 项均来自上述实测公开页或已核对官方页，不含需登录或仅年付折月的未确认档位）。


## 2026-12-17：韩元单位与跨区域隔离

- 用同一域名、各页面独立的语言头对 [Apple Music 韩国](https://www.apple.com/kr/apple-music/) 和 [美国](https://www.apple.com/apple-music/) 公开 HTML 做非生产回放，两区分别匹配个人与家庭共两档。韩区只认明确套餐下试用后按月支付的整数韩元，不认 Apple One 或 FAQ。测试中的 29,000 韩元仅用于验证换算量级，不是定价配置。
- [Frankfurter v1 最新工作日接口](https://frankfurter.dev/v1/) 单次请求同日的 CNY/USD、KRW/USD，前者除以后者得到每韩元的人民币价格。CNY、USD 以分保存，KRW 以元保存；只有最后的人民币分取整。非生产回放收到两个币种，汇率日为 2026-12-16。
- 缺失报价时仅复用仍在 7 天有效期内的已验证汇率，不更新其交易日。采集质量记录各币种实际日期及是否复用缓存。过期或无汇率时折算为空。韩区官价保留为独立参考，不进入原有的最低价、锚点或美区月付基准接口。

## 美区 ChatGPT / Netflix：无可验证月价时

仍只请求已登记的公开页面，不改地区、不开代理、不读取脚本内金额，也不从其他地区或历史基准补价。[ChatGPT Go 帮助页](https://help.openai.com/en/articles/11989085-what-is-chatgpt-go)将价格查询指向[定价页](https://chatgpt.com/pricing/)；[Plus 帮助页](https://help.openai.com/en/articles/6950777-what-is-chatgpt-plus)并不同时覆盖 Go 和 Plus。[Netflix 帮助页](https://help.netflix.com/en/node/24926)按国家显示内容；其他查询参数的页面快照不足以证明有稳定、独立的美区定价源。

两源 HTTP 成功但无可入库报价时，在现有 `collector_runs.error_summary` 后附固定原因、受限语言类别、目标标签数、美元符号金额数、韩元标记数、Netflix 美元价格区标记、冲突套餐数。美元符号计数本身不证明币种为 USD；网页语言也不能证明价格地区。标签数是可见匹配次数，不是可入库报价数。仅持久化固定分类和计数，不保留网页、URL 查询、原价、会话或任意语言标签。语言/币种不符、缺标题或美元金额、金额冲突继续留空，不影响其他采集器。仅凭已部署版本出现上述诊断，不能宣称生产价已恢复。

ChatGPT 的全球定价页即使标记为 `en-US`，裸 `$` 也不能证明币种。Go 和 Plus 的每笔月价必须与明确的 `US$` 或 `USD` 紧邻；否则留空，并在无可入库报价时记录 `missing_explicit_usd`。Netflix 仍以明确的 `Pricing (US Dollar)` 区域标题守门。
