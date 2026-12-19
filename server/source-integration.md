# 数据源合流与第二梯队验收

## 部署分类

`COLLECTOR_ENABLED` 默认关闭。以下是配置与验证状态，不是已部署或所有站点线上可用的承诺。

- **无需站点密钥，代码已有默认地址**：AI价网、Frankfurter、OpenRouter、LiteLLM、models.dev、MofCloud、United Compute、pydantic/genai-prices、Real API Pricing、星芒芒；Sinan、AI API Price（`llms.txt` 与订阅 Markdown）、水獭也有默认地址，但云端直取遇 403，需要从 Azure 确认访问。不要绕过阻断。MofCloud、United Compute、genai-prices、Real API Pricing 本次从云端直接读到 HTTP 200。
- **示例文件提供地址，代码默认空**：`KKAM_URL`、`STEAM_URL`、`CHEAPSHARK_URL`。Steam 仍需对应 AppID，CheapShark 只接受合规 Steam 报价。旧 .env 中的空值会盖掉新默认，按需更新。
- **有默认 URL，需分别注入密钥**：`CCCSUP_SIGN_KEY`、`DAYU_SIGN_KEY`、`WYHAO68_SIGN_KEY`、`YIKE_SIGN_KEY`。缺失时不发请求；按既有策略熔断告警。真实密钥只放部署环境。
- **第二梯队静态核验通过，默认关**：分别设置 `QY91_URL` / `QY91_SIGN_KEY`、`XMFAKA_URL` / `XMFAKA_SIGN_KEY`、`YICHUANG_URL` / `YICHUANG_SIGN_KEY`、`QCQCQ_URL` / `QCQCQ_SIGN_KEY`，只在 Azure 游客验收通过后开启。URL 格式见 .env.example。
- **Massive Sources 新默认**：`PORKBUN_URL=https://api.porkbun.com/api/json/v3/pricing/get`、`TOKENPRICE_URL=https://tokenprice.cc/md/relay/gpt.md`、`XIANBAO_URL=https://new.xianbao.fun/api/v1/meta`（也可用该站 `https://new.xianbao.fun/feed.php`）、`V2EX_FREE_URL=https://www.v2ex.com/feed/free.xml`。无需站点密钥；设为空可停用。旧、不兼容的非空 URL 不会被调度，来源状态为 degraded，并只记录脱敏告警。
- **新发卡模板默认关**：确认具体站点匿名 CNY 报价、规格和库存后，分别设置 `DUJIAO_NEXT_URL` / `DUJIAO_NEXT_CURRENCY=CNY`、`ACG_FAKA_URL` / `ACG_FAKA_CURRENCY=CNY`。这两个旧单站配置默认关闭；下文的内置 AI 候选独立探测。
- **中转源配置**：`NEW_API_BASES`、`SUB2API_BASES` 可用逗号分隔覆盖默认站点，留空关闭相应默认列表；兼容旧的 `NEW_API_BASE` 与 `SUB2API_PRICING_URL`。Zivv、OneHop 分别由 `ZIVV_URL`、`ONEHOP_URL` 控制，美元报价需要有效汇率。水獭另用 `OTTER_GITHUB_URL`。
- **已退役**：`kbb`、`kbb_mingyang`、`kbb_6cdk`、`kkam_tysqu`、`quova`。不调度、不展示来源面板、不删历史来源行或外键。

Sinan 是模型锚点与 relay 参考源，不再绑定 A100 商品 SPU。它每小时运行，避免 3 小时 relay TTL 被每日一次的调度拖出空窗。水獭、AI API Price 和 Real API Pricing 是参考层，不占最低推荐价。

## 第二梯队

已交叉核对公开分类代码中的 `GET /front/goods/goods_list`、关键词首页、`code=200/data.list`、价格库存字段与公开 `/goods?id=`。这能证明前端协议兼容，**不证明**实际游客签名、价格、库存或 SKU 已在线验证。未向新站发送签名请求。

| 标识 | 第一方分类代码 | 结论 |
|---|---|---|
| qy91 | [分类模块](https://qy.91qy.cn/template/front/diy/static/js/chunk-55213243.cdb293b5.js) | 可选，默认关 |
| xmfaka | [分类模块](https://vip.xmfaka.vip/template/front/diy/static/js/chunk-55213243.7c8ca711.js) | 可选，默认关 |
| yichuang | [分类模块](https://shop.yichuangquanyi.com/template/front/default/static/js/chunk-4c6203e3.ef00fcab.js) | 虽用不同前端外观，协议匹配；可选，默认关 |
| qcqcq | [分类模块](https://qc.qcqcq.com/template/front/diy/static/js/chunk-55213243.7c8ca711.js) | 可选，默认关 |
| lm96 | [分类模块](https://vip.lm96.cn/template/front/diy/static/js/chunk-55213243.7c8ca711.js) | 首页内容与 xmfaka 相同，尚不能确认同库；不双接 |
| lind0 | [分类模块](https://vip.lind0.cn/template/front/diy/static/js/chunk-55213243.7c8ca711.js) | 静态资源曾约 23 秒，首页复查 HTTP 522；暂不注册 |

Azure 验收：逐站先用一个非空关键词验证游客第一页、CNY 单价、库存、购买深链与相同月卡规格；记录状态码和耗时，以脱敏夹具校验后再启用。对照两荟享域的商品 ID 与价格，不重复制入；复查 lind0 首包和超时。任何 403/验证码/登录墙不绕过。仅允许游客字段，无 Cookie、Authorization、个人信息或全量请求。

## 公共协议与参考价

- [Dujiao-Next 公共控制器](https://github.com/dujiao-next/dujiao-next/blob/main/internal/modules/catalog/product/transport/http/public_handler.go#L107-L154) 与 [商品 DTO](https://github.com/dujiao-next/dujiao-next/blob/main/internal/modules/catalog/product/transport/presenter/product.go)：`GET /api/v1/public/products`，非空 `search`、`page=1`、`page_size=20`；读 `status_code=0/data[]`。按 `id+skus[].id` 去重、`title+spec_values`、公开 `price_amount`（按 SKU）、`is_active/stock_status/is_sold_out`，多语言标题与规格按游客站点语言读取；只收显式 guest 且最小购买量 ≤1，空 purchase_type 不当游客。链接为 /products/{slug}。列表未明示币种，先确认币种与金额单位以及实施站点，不取会员/批发价。
- [acg-faka 原始前端](https://github.com/lizhipay/acg-faka/blob/main/assets/user/js/trade.js) 与 [控制器](https://github.com/lizhipay/acg-faka/blob/main/app/Controller/User/Api/Index.php#L68-L262)：`GET /user/api/index/commodity`，非空 `keywords`、`page=1`、`limit=20`，可选 `categoryId`；`limit=0` 为全量，禁止。读 `data[]/total`，映射 `id/name/price`（不用 `user_price`）、`stock_state/stock/delivery_way`，库存隐藏时不还原数量；0 无货，1–4 为在售分档。具体部署实例的币种与游客购买范围仍需核验；公开同站 `/item/{id}`，忽略 owner，自动发货不能直接当卡密。
- [TokenPrice 生成器](https://github.com/tokenprice-cc/ai-coding-prices/blob/main/scripts/build.mjs) 与 [GPT 数据文件](https://github.com/tokenprice-cc/ai-coding-prices/blob/main/docs/relay/gpt.md)：已核仓库快照是 `docs/relay/*.md`，源为 `https://tokenprice.cc/md/relay/<系列>.md`，无已核实的 JSON/CSV。独立 T4 解析“每百万词元价格（人民币）”表，保留模型、官方输入/输出、中转最低/中位、CNY/百万、页面北京时间和来源署名；不把官方合作项当普通市场报价，不映射订阅 SPU。不复用旧 USD 校验器。

## 公开价格扩展

- [Porkbun](https://porkbun.com/products/domains)：仅取 .com、.net、.org、.xyz、.dev、.io、.me、.app 标准注册及续费价，按 8 × 2 个独立 SPU 比较，不使用优惠码、转入价或特定域名查询。美元年价须有未过期的 Frankfurter 汇率。
- TokenPrice 只读 GPT 人民币/百万词元表，保留北京时间与六列数据供管理端核验。仅官方输入列作 T4 对照，计算美元离散度前必须先有有效汇率，不进推荐、订阅或中转报价。
- 单卡小时租用新增 H100 80GB、L40S 48GB、T4 16GB、L4 24GB、A10 24GB 与 RTX 4090 24GB；不匹配缺显存的卡型，Spot 与按需价隔离。
- Steam 国区 52 个标准版 AppID 一次批量查询；CheapShark 按 DealRating 批量读取 Steam 商店前 60 条美区参考价，每条按 steamAppID 匹配，不保证每日都命中。两个来源各自含重试最多 4 次。各站按上海日历日一次、同域请求间隔至少 5 秒。

## 首批 20 个 SPU 的绑定巡检

- #1–2（ChatGPT Plus / Claude Pro）：AI价网、KKAM，另补水獭、AI API Price、Real API Pricing 参考绑定。水獭和 AI API Price 的两项由现有脱敏夹具验证，不是本次在线结果。
- #3–4（Cursor Pro / Gemini Pro）：原 AI价网、KKAM，补 Real API Pricing。其公开 CSV 实见 #1–4（Gemini Pro 的精确 plan 是 Google AI Pro），未命中 #5 Perplexity Pro。
- #5、#11–12：AI价网、KKAM。#7–10、#16：另有星芒芒。
- #6、#13–15：百度网盘、B 站、爱奇艺、腾讯视频。AI价网/KKAM/星芒芒，加已有四个 DIY 和四个默认关闭的同协议 DIY；绑定仅表示解析器可识别该规格，不等于每站有货。
- #17–18：仅 AI价网高风险观察；#19：MofCloud、United Compute（公开样本有 A100 单卡）；#20：Steam、CheapShark。
- 补 9 个开放/参考源显式绑定、16 个可选 DIY 模板绑定，移除退役源 12 个旧绑定与 Sinan 的旧商品绑定。所有采集报价都必须命中来源绑定，不再凭任意来源传入的 canonical product_key 跳过核验。模型锚点和 relay 行不使用商品 SPU 绑定。

## 会员目录与调度

- 可比价候选只按明确规格归类。新增 178 个目录项，类别限 AI 订阅、影音、网盘、办公及生活会员。现有 299 项中上述五类风险正常的规格为 219 项，**不是 219 个在售商品**。季卡、年卡按 90/365 天，连续包月不是单月月卡，家庭版和 TV 联合会员单列。不能通过目录名称推断价格、渠道或库存。
- [官方基准](official-verification.md)与[国内游客价](domestic-guest-probes.md)分渠道记录。已核准的第一方页面只写入官方价基准，无法唯一识别的金额不入库。未证实免签的新增 DIY 候选默认关闭，必须单站显式配置。
- 每次启动时，先去除未启用与已永久退场的入口，再把日任务均摊至 24 小时、小时任务均摊至 60 分钟。日任务在偶数秒、小时任务在奇数秒，跨周期不抢同一秒。无论手工触发还是定时触发，都保留已有域名间隔和轮次预算。
- 生活优惠池最多 40 条，对同一原文链接去重。审核有两类候选竞争时，每批至少一半留给未匹配报价，单条批次轮换，不增加 45 秒时间预算或每轮 4 批上限。以 250 条未匹配报价、40 条优惠和离线模型响应验证，默认批量 20 时最多 80 项/轮；不代表真实网络吞吐。

## Massive Sources 与上线边界

- GPU 和 Steam 扩充仍按硬件规格、公开库存与地区分币种；Porkbun 只用公开非溢价年度报价，注册与续费分别绑定，不把首年价当续费价。
- 生活优惠只入 `life_deals`，展示公开标题与原站链接，不进任何比价榜。线报酷只走 meta / feed / search 或 RSS，V2EX 只取 free、deals、share 节点 Atom，其他频道详见[生活优惠核验](life-feed-verification.md)；不访问 shenghuo 或帖子中的外链。静态订阅基准独立展示来源、核对时间和币种，不入实时榜单。
- 新来源沿用同站至少 5 秒、每轮至多 50 次（含重试）、每日一轮的规则；Sinan 与[中转定价源](relay-verification.md)采用 B 档每小时刷新，报价按 3 小时 TTL 或更早的汇率到期时间失效；站点独立失败降级。新发卡模板仅非空关键词首页，封禁或路径错误直接停止；429 / 5xx 有界退避，保留传统 KKAM / 星芒芒对 429 的立即熔断。
- 本轮验证限本地、公开匿名端点与 GitHub CI，未访问 Azure、未更改线上配置或部署。

## 独角数卡 Classic / Kami 公开 HTML 搜索

`app/catalog/registry.py` 中的 `HTML_CARD_HOSTS` 已清空。9 个旧 HTML 入口已停用；另外 13 家此前已迁到 ACG。历史记录不删除，旧配置不会恢复已停用入口。后续须先在注册表审核并登记新的 HTML 域名。默认 `CARD_HTML_SEARCHES={}`，仅在确认站点支持**服务端按关键词过滤的匿名 HTML 首页**且单价为人民币元后启用。按域名增删配置项，重启 API 和 worker 后生效。停用不删历史外键。无需 Cookie、密钥或 `COLLECTOR_PARAMS`。

以下仅为配置结构，不代表任何站点的真实路径，示例域名不在白名单内：

```dotenv
CARD_HTML_SEARCHES='{"classic.example":{"template":"dujiao_classic","path":"/goods/search","keyword":"q","currency":"CNY"},"kami.example":{"template":"kami_web","path":"/products","keyword":"keyword","currency":"CNY"}}'
```

- `path` 仅限公开搜索/商品列表路径，不接受完整 URL、查询串、根路径、订单搜索；`keyword` 为站点已核实的搜索字段（q、s、keyword、keywords、search、query、name）。只发带非空词与 `page=1` 的 GET。每站每日一轮，最多 21 词，每词含重试最多 4 请求，单轮预算 50。剩余不足 4 次时不再发下一词，已取得的结果标为 partial 并统计跳过词数；间隔至少 5 秒。HTTP 429/5xx 有界退避，403、重定向、验证码或非预期 HTML 直接停止，不探测其他路径。
- Classic 识别公开的 `/buy/{数字ID}` 商品锚点；Kami 识别 `/products/{slug}`、`/item/{id}` 等同站商品卡。只保留明确游客价格，库存不明时不推断有货，拒绝跨站、附带查询串或片段的链接。共享账号等凭据类条目不进入本轮报价；非月卡不作为月卡比价。
- 不能把前端本地筛选用作服务端搜索。例如 [Classic 分支的首页控制器](https://github.com/Miks221/dujiaoka_e/blob/master/app/Http/Controllers/Home/HomeController.php) 取出整组商品，[Hyper 模板](https://github.com/Miks221/dujiaoka_e/blob/master/resources/views/hyper/static_pages/home.blade.php) 在浏览器内筛选。只有这种首页的站点应保持停用。测试仅使用脱敏模拟页面，不代表对应站点已上线。


## AI 发卡站的单次探测和转正

- 总开关仍为 `COLLECTOR_ENABLED`。45 个内置 ACG 域名（含原 13 个 HTML 候选）通过同域 `/user/api/index/commodity` 做 `keywords` 搜索。另有 14 个 Dujiao-Next 候选通过 `/api/v1/public/products` 按 `search` 搜索，见 [实测记录](card-probe-evidence.md)。旧 `ACG_FAKA_URL` / `DUJIAO_NEXT_URL` 配合相应 `_CURRENCY=CNY` 仍支持其他自选站；指向已内置站时以新键为准，不重复调度。旧来源和外键不删除，旧 HTML 报价不再进入实时列表或排行。
- `academicgate.org`、`catcard.uk` 的 `/api/products` 按游客 `price` 元价解析；`ikunlove.best` 的 `/api/shop/products` 按 `data.products` 的 `priceCents` 分价解析。两类均只接受明确 CNY 声明，`search` 关键词与返回标题不符时中止。无游客价、需登录、非 CNY、凭据或联系方式不采集。这里记录的是受支持的响应格式，不代表所有部署均实测可用。
- 每站首轮只发 1 次非空关键词 GET（第 1 页、最多 20 项、最多 512 KiB）；有有效商品才进入次日正常调度。无效结构、空探测、403/404、重定向或超时记录 `probe_unavailable` 并静默禁用。普通同步、重启、关闭再开启总开关都不会清除此状态。首轮遇 429/5xx 不立即重试，按原熔断策略处理。转正后 AI 每轮最多 8 个词，国内会员最多 15 个词，整轮含重试最多 50 请求，每词含重试最多 4 次，按域名每日一轮且请求间隔至少 5 秒。
- 采集成功与可比价并非同义。新站无来源显式绑定时先保留为未匹配候选，只有经过现有 AI 审核、价格与规格校验的真实游客报价才进入可比价池。

## 大规模公开无密钥源与直绑扩充（2026-12-16）

- 新增 9 个合法公开、无需登录密钥的 T1 数据源（匿名 `GET`、`follow_redirects=False`、`Accept-Encoding: identity`、单站间隔 >= 5s、单轮 <= 50 次请求），默认在 `config.py` 中启用（仍受总开关 `COLLECTOR_ENABLED` 控制，`.env` 设为空字符串可独立关闭）：
  - **游戏**：`gog`（`https://api.gog.com/products/prices?countryCode=CN&currency=CNY`，按 `GOG_GAMES` 精确 1:1 映射 20 款国区人民币游戏，`delivery="GOG 国区"`）；`steam`（默认开启，按每批 50 个 `appid` 请求扩展至 100 款游戏）与 `cheapshark`（默认开启）。
  - **GPU 算力**：`shadeform`（`https://api.shadeform.ai/v1/instances/types`，仅单卡正整数美分时价）与 `vast_ai`（`https://console.vast.ai/api/v0/bundles/`，仅 `verification=verified`、`rentable=true` 单卡、显存 <=8% 容差对齐，按最便宜前 3 个认证节点入库，`delivery="算力市场卡时"`），保留严格显存校验（`a100-40gb-hour` 与 `a100-80gb-hour` 严格隔离）。
  - **域名**：`dnsimple`（`https://dnsimple.com/tlds` 标准 1 年注册与续费价，`delivery` 分别为 `"域名托管注册"` / `"域名托管续费"`）与 `namecom`（`https://www.name.com/pricing` 首页公开标准注册价，绝不把划线原价推断为续费价，`delivery="Name.com 注册"`）。`cfdomainpricing.com` 因需外部脚本或非结构化维护而不纳入 T1 排榜。
  - **VPS 月付**：`vultr`（VC2 常规月付，含 1c1g 至 6c16g）、`linode`（nanode/standard 常规月付）、`aws_lightsail`（`us-east-1` 标准 Linux IPv4 套餐按 744h 月封顶计算）、`ovh_vps`（`ovhSubsidiary=US` 默认月续费价，独立 `delivery="OVHcloud 月付"` 分组避免与美系云厂商横向触发误杀）。
- 目录 `spu_mapping.yaml` 扩至 435 个 SPU（保持既有 ID `1–605` 不变），为精确规格直绑的 `kkam` / `kbb_xmang` / 内置 62 个发卡站补齐显式绑定，模糊/短期/凭据类标题仍留 `unmatched` 或高风险隔离；Dujiao-Next/ACG 对“20/100/200/500美元套餐”标题额外施加 `price >= tier * 3` 人民币底线校验，严防美元数字直接当人民币入库。


### 公开来源故障的人工处置

以白名单的实际采集路径、策略/请求预算与解析结果为依据，不拿首页 200 代替报价恢复（Sub2API 的快照路径为 `/api/public/transit/v1/snapshot`）。超时、429、5xx 属于临时故障；保留同域限频、每日轮次及原有熔断，连续三个采集周期失败后低频复查。公开接口返回 401 时不提交凭据、不换身份重试；查官方公开访问条件并观察后续周期。单次 HTTP 状态、一次返回 JSON 或首页可达都不是永久退役／恢复的依据。确认撤下、仅限登录或授权不适用时，由管理员决定停用并保留历史外键。

学生权益核验按公开材料分批进行（可每批 3–5 项）。集合有变化即通知，未变化最多每周提醒一次；提醒不改变权益的资格和有效期，日报照常持久化。
