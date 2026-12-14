# LitePrice (简比价) 官方品牌图标库（修复 + 全品类扩展版）

- 收录总计：**75** 个官方品牌图标（`svg/` 原始矢量 + `drawable/ic_brand_*.xml` 修复版 Android VectorDrawable）。
- 开源合规来源：
  - `simple-icons`（CC0-1.0）
  - `lobehub/lobe-icons`（MIT）
  - `bytedance/IconPark` / 官方矢量（Apache-2.0）
- 打包体积控制：全量素材存放在仓库根目录 `assets_source/brand_icons/`（**不参与 APK 打包**）。仅将页面实际引用到的图标按需拷入 `app/src/main/res/drawable/`（当前已入库 19 个：`18` 个既有图标修复覆写 + `ic_brand_wps.xml`）。
- 兜底说明：`夸克网盘` 暂未收录于上述合规开源官方矢量库，继续保留 `BrandBadge` 中的 `Icons.Rounded.CloudQueue` 兜底图标，不伪造非官方图形。

## 转换与修复说明（`convert_svg_to_vd.py`）

可随时运行 `python3 assets_source/brand_icons/convert_svg_to_vd.py` 从 `svg/` 重新生成并校验全部 `drawable/ic_brand_*.xml`：

1. **弧线语法严格拆解**：按 W3C SVG Path 语法词法解析所有 `A`/`a` 命令，强制用空格分隔 7 个参数与单字符标志位（修复 `applemusic`、`openai`、`deepseek_color` 等紧缩标志位在 Android `PathParser` 中的变形与锯齿）。
2. **`evenOdd` 镂空填充继承**：自动从 `<svg>` / `<g>` / `<path>` 及 `<style>` CSS 类提取 `fill-rule="evenodd"` 并输出 `android:fillType="evenOdd"`（修复 `openai`、`cursor`、`githubcopilot` 等实心遮挡问题）。
3. **原生 `<linearGradient>` 转换**：通过 `<aapt:attr name="android:fillColor"><gradient .../></aapt:attr>` 完整转换 `azure_color`、`gemini_color`、`poe_color` 的线性渐变（同时支持 `userSpaceOnUse`、`objectBoundingBox`、多 stop 及 `gradientTransform`）。
4. **非正方形 `viewBox` 居中规范化**：对 `wps`、`xunlei`、`youku` 自动扩展正方形 `viewport` 并用 `<group android:translateX/Y>` 居中，防止 `24dp × 24dp` 拉伸失真。
5. **CSS 命名色修复**：修复 `mistral_color` 中的 `gold` 为 `#FFD700`。

## 收录清单

| 文件名 | 分类 | 来源 | 默认主色 | evenOdd | 渐变 | 备注 |
| --- | --- | --- | --- | --- | --- | --- |
| `ic_brand_1password.xml` | DevCloud | simple-icons | `#0094F5` | 否 | 否 | - |
| `ic_brand_alibabacloud.xml` | DevCloud | simple-icons | `#FF6A00` | 否 | 否 | - |
| `ic_brand_alipay.xml` | Domestic | simple-icons | `#1677FF` | 否 | 否 | - |
| `ic_brand_anthropic.xml` | AI | simple-icons | `#191919` | 否 | 否 | - |
| `ic_brand_apple.xml` | DevCloud | simple-icons | `#000000` | 否 | 否 | - |
| `ic_brand_applemusic.xml` | Media | simple-icons | `#FA243C` | 否 | 否 | - |
| `ic_brand_azure_color.xml` | DevCloud | lobe-icons | `#0078D4` | 否 | 是 | - |
| `ic_brand_baidu.xml` | Domestic | simple-icons | `#2932E1` | 否 | 否 | - |
| `ic_brand_bilibili.xml` | Domestic | simple-icons | `#00A1D6` | 否 | 否 | - |
| `ic_brand_claude_color.xml` | AI | lobe-icons | `#D97757` | 否 | 否 | - |
| `ic_brand_cloudflare.xml` | DevCloud | simple-icons | `#F38020` | 否 | 否 | - |
| `ic_brand_cohere_color.xml` | AI | lobe-icons | `#39594D` | 是 | 否 | - |
| `ic_brand_cursor.xml` | AI | lobe-icons | `#000000` | 是 | 否 | - |
| `ic_brand_deepseek_color.xml` | AI | lobe-icons | `#4D6BFE` | 否 | 否 | - |
| `ic_brand_digitalocean.xml` | DevCloud | simple-icons | `#0080FF` | 否 | 否 | - |
| `ic_brand_discord.xml` | Media | simple-icons | `#5865F2` | 否 | 否 | - |
| `ic_brand_docker.xml` | DevCloud | simple-icons | `#2496ED` | 否 | 否 | - |
| `ic_brand_doubao_color.xml` | AI | lobe-icons | `#3B82F6` | 否 | 否 | - |
| `ic_brand_figma.xml` | DevCloud | simple-icons | `#F24E1E` | 否 | 否 | - |
| `ic_brand_gemini_color.xml` | AI | lobe-icons | `#4285F4` | 否 | 是 | - |
| `ic_brand_github.xml` | DevCloud | simple-icons | `#181717` | 否 | 否 | - |
| `ic_brand_githubcopilot.xml` | AI | lobe-icons | `#000000` | 是 | 否 | - |
| `ic_brand_gitlab.xml` | DevCloud | simple-icons | `#FC6D26` | 否 | 否 | - |
| `ic_brand_google.xml` | DevCloud | simple-icons | `#4285F4` | 否 | 否 | - |
| `ic_brand_googlecloud.xml` | DevCloud | simple-icons | `#4285F4` | 否 | 否 | - |
| `ic_brand_grok.xml` | AI | lobe-icons | `#000000` | 是 | 否 | - |
| `ic_brand_groq.xml` | AI | lobe-icons | `#F55036` | 是 | 否 | - |
| `ic_brand_huggingface_color.xml` | AI | lobe-icons | `#FFD21E` | 否 | 否 | - |
| `ic_brand_jetbrains.xml` | DevCloud | simple-icons | `#000000` | 否 | 否 | - |
| `ic_brand_kimi_color.xml` | AI | lobe-icons | `#1E88E5` | 否 | 否 | - |
| `ic_brand_linear.xml` | DevCloud | simple-icons | `#5E6AD2` | 否 | 否 | - |
| `ic_brand_midjourney.xml` | AI | lobe-icons | `#000000` | 是 | 否 | - |
| `ic_brand_mistral_color.xml` | AI | lobe-icons | `#FA520F` | 否 | 否 | - |
| `ic_brand_mongodb.xml` | DevCloud | simple-icons | `#47A248` | 否 | 否 | - |
| `ic_brand_namecheap.xml` | DevCloud | simple-icons | `#DE3723` | 否 | 否 | - |
| `ic_brand_neteasecloudmusic.xml` | Domestic | simple-icons | `#D43C33` | 否 | 否 | - |
| `ic_brand_netflix.xml` | Media | simple-icons | `#E50914` | 否 | 否 | - |
| `ic_brand_notion.xml` | DevCloud | simple-icons | `#000000` | 否 | 否 | - |
| `ic_brand_obsidian.xml` | DevCloud | simple-icons | `#7C3AED` | 否 | 否 | - |
| `ic_brand_ollama.xml` | AI | lobe-icons | `#000000` | 是 | 否 | - |
| `ic_brand_openai.xml` | AI | lobe-icons | `#000000` | 是 | 否 | - |
| `ic_brand_openrouter.xml` | AI | lobe-icons | `#000000` | 是 | 否 | - |
| `ic_brand_perplexity_color.xml` | AI | lobe-icons | `#20808D` | 否 | 否 | - |
| `ic_brand_playstation.xml` | Media | simple-icons | `#003791` | 否 | 否 | - |
| `ic_brand_poe_color.xml` | AI | lobe-icons | `#5E43F3` | 是 | 是 | - |
| `ic_brand_postman.xml` | DevCloud | simple-icons | `#FF6C37` | 否 | 否 | - |
| `ic_brand_qq.xml` | Domestic | simple-icons | `#EB1923` | 否 | 否 | - |
| `ic_brand_qwen_color.xml` | AI | lobe-icons | `#615CED` | 否 | 否 | - |
| `ic_brand_raycast.xml` | DevCloud | simple-icons | `#FF6363` | 否 | 否 | - |
| `ic_brand_redis.xml` | DevCloud | simple-icons | `#FF4438` | 否 | 否 | - |
| `ic_brand_siliconcloud_color.xml` | AI | lobe-icons | `#7C3AED` | 是 | 否 | - |
| `ic_brand_spotify.xml` | Media | simple-icons | `#1DB954` | 否 | 否 | - |
| `ic_brand_steam.xml` | Media | simple-icons | `#000000` | 否 | 否 | - |
| `ic_brand_suno.xml` | AI | lobe-icons | `#000000` | 是 | 否 | - |
| `ic_brand_supabase.xml` | DevCloud | simple-icons | `#3ECF8E` | 否 | 否 | - |
| `ic_brand_tailscale.xml` | DevCloud | simple-icons | `#242424` | 否 | 否 | - |
| `ic_brand_taobao.xml` | Domestic | simple-icons | `#FF5000` | 否 | 否 | - |
| `ic_brand_telegram.xml` | Media | simple-icons | `#26A5E4` | 否 | 否 | - |
| `ic_brand_tiktok.xml` | Domestic | simple-icons | `#000000` | 否 | 否 | - |
| `ic_brand_together_color.xml` | AI | lobe-icons | `#0F6FFF` | 否 | 否 | - |
| `ic_brand_twitch.xml` | Media | simple-icons | `#9146FF` | 否 | 否 | - |
| `ic_brand_vercel.xml` | DevCloud | simple-icons | `#000000` | 否 | 否 | - |
| `ic_brand_vertexai_color.xml` | AI | lobe-icons | `#4285F4` | 是 | 否 | - |
| `ic_brand_wechat.xml` | Domestic | simple-icons | `#07C160` | 否 | 否 | - |
| `ic_brand_weibo.xml` | Domestic | simple-icons | `#E6162D` | 否 | 否 | - |
| `ic_brand_windsurf.xml` | AI | lobe-icons | `#000000` | 是 | 否 | - |
| `ic_brand_wps.xml` | Domestic | IconPark/Official | `#E13B2F` | 是 | 否 | 非正方形源居中 (35.969x35.969) |
| `ic_brand_x.xml` | Media | simple-icons | `#000000` | 否 | 否 | - |
| `ic_brand_xiaohongshu.xml` | Domestic | simple-icons | `#FF2442` | 否 | 否 | - |
| `ic_brand_xunlei.xml` | Domestic | IconPark/Official | `#0088FF` | 是 | 否 | 非正方形源居中 (33.406x33.406) |
| `ic_brand_youku.xml` | Domestic | IconPark/Official | `#00A0E9` | 是 | 否 | 非正方形源居中 (33x33) |
| `ic_brand_youtube.xml` | Media | simple-icons | `#FF0000` | 否 | 否 | - |
| `ic_brand_youtubemusic.xml` | Media | simple-icons | `#FF0000` | 否 | 否 | - |
| `ic_brand_zhihu.xml` | Domestic | simple-icons | `#0084FF` | 否 | 否 | - |
| `ic_brand_zhipu_color.xml` | AI | lobe-icons | `#3859FF` | 否 | 否 | - |
