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
| [Google One · Google AI Pro / Ultra 入门档](https://one.google.com/about/google-ai-plans/?gl=US&hl=en-US) | 2 | `gemini-pro` 19.99、`gemini-ultra` 99.99 |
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

## 未采为当前官方原价的项目

- [Cursor](https://cursor.com/pricing) 和 [Windsurf](https://windsurf.com/pricing) 已转到其他品牌；[Grok](https://grok.com/pricing) 现售档不等于旧 SuperGrok；Claude Ultra 不按 Max 20x 处理。
- [Notion](https://www.notion.com/en-us/pricing) Business 含 AI，但展示每席折月、年付切换，不把它当作单购 Notion AI 月卡；[Perplexity](https://www.perplexity.ai/enterprise/pricing) Max 页展示年付折月，不能直接作为月费。
- [爱奇艺](https://apps.apple.com/cn/app/id393765873) 与 [夸克](https://apps.apple.com/cn/app/id1160172628) 同名连续包月有多个金额，无法唯一判断档位。[京东 PLUS](https://dir.jd.com/guide/jd-geo-guide-jing-dong-plus-hui-yuan-chong-zhi-v1) 指南给的是参考价；[88VIP](https://www.alibabagroup.com/en-US/document-1491587545585156096) 为历史发布稿且有资格条件。不将这些值冒充当前常规原价。
