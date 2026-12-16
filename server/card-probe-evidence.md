# 发卡站首轮筛选记录（2026-12-16）

仅访问公开游客商品页及公开定价配置，不使用用户资料、不登录、不跟随站外跳转。域名与模板取自 [公开商店目录](https://ai.pricememo.cn/shops?source_platform=independent) 中明示的协议和原店入口。下表每个域名链接到对应目录记录。协议定义与上游代码见 [来源接入说明](source-integration.md)。

## 旧 HTML 路由

以下 9 个旧键全部停止调度，从实时查询中过滤；不删除 sources 或历史关联记录。未证明支持过滤的首页不作为商品列表。两家另有可核验的独角 JSON 入口，重新走候选探测，不沿用旧 HTML 健康状态。

| 主机 | 首页 HTTP 与处置 |
|---|---|
| 98-xj.com | 200，未确认服务端关键词 HTML 搜索 |
| ac-card.org | 200，未确认过滤接口 |
| burstpro-ai.online | 200，转独角 JSON 候选 |
| card.kxandyou.com | 200，管理端页面，不作游客入口 |
| fk.txspvip.xyz | 503，不启用 |
| geekaihub.com | 200，New API 页面，非会员 HTML 搜索 |
| kapay.shop | 200，转独角 JSON 候选，缺购买下限的商品仍过滤 |
| morimm.com | 请求超时，不启用 |
| shop.auto-subscribe.com | 200，未确认过滤接口 |

## 29 个独立候选（27 个新增域名、2 个原 HTML 域名）

- 41 条有协议标记的目录记录中，6 条未能定位原店、6 条已在现有 ACG 列表，去重后 15 家 ACG、14 家 Dujiao-Next。所有站点均在总开关之后走单次探测，不把目录价格复制入库。
- ACG：GET `/user/api/index/commodity?keywords=GPT&page=1&limit=20`，检查 `code, data[].{id,name,status,price,stock_state}`；不取会员价。Dujiao-Next：GET `/api/v1/public/products?search=GPT&page=1&page_size=20`，检查 `status_code, data[].{id,slug,title,purchase_type,price_amount,skus}`；另从公开 `/api/v1/public/config` 确认这 14 家使用 CNY，采集运行时不再额外请求配置。
- 19 家返回 HTTP 200 且列表非空，10 家在本次时限内无响应。**只验证了响应结构和首项字段，不代表 19 家均有合规可比商品**。例如 member、缺少必要字段或未确认有库存的条目不能直接用于推荐。每个候选首轮只发一个关键词请求，无有效游客商品则按 `probe_unavailable` 停用；超时不推断永久失效。
- 另外两家公开异次元模板（fly6516.com HTTP 503、yyds.diy HTTP 200 但无 data 数组）不接入。

| 类型 | 主机与公开目录证据 | GET GPT 第 1 页 |
|---|---|---|
| ACG | [502ai.vip](https://ai.pricememo.cn/shops/acg-faka-4f9b56f3da03f46a33851b0e) | 超时，待首探 |
| ACG | [aitaopu.com](https://ai.pricememo.cn/shops/acg-faka-e75e61b0360778b4bfaacdea) | 200 / 9 项，首项 stock_state=4 |
| ACG | [aliadafu.cc](https://ai.pricememo.cn/shops/acg-faka-fb6522794417af157b15bebc) | 200 / 16 项，首项 stock_state=4 |
| ACG | [dimosky.com](https://ai.pricememo.cn/shops/acg-faka-8a5c8aef1d7f356bb850aab3) | 200 / 2 项，首项 stock_state=3 |
| ACG | [faka.bbanai.site](https://ai.pricememo.cn/shops/acg-faka-6d44301188c275ffc05f0048) | 超时，待首探 |
| ACG | [fk.10886.xyz](https://ai.pricememo.cn/shops/acg-faka-0ea7f32f9d9dab9df54d2b27) | 200 / 11 项，首项 stock_state=4 |
| ACG | [google7676.top](https://ai.pricememo.cn/shops/acg-faka-ad43df61eae8e28ef815f900) | 200 / 5 项，首项 stock_state=3 |
| ACG | [myaistore.vip](https://ai.pricememo.cn/shops/acg-faka-5dc8dc0832e9ad046979750d) | 超时，待首探 |
| ACG | [shop.rainmakerplan.com](https://ai.pricememo.cn/shops/acg-faka-2b53b6944a4d73df9a90a504) | 超时，待首探 |
| ACG | [store.codesky.qzz.io](https://ai.pricememo.cn/shops/acg-faka-3480bba89140c7367a99e166) | 200 / 7 项，首项 stock_state=0 |
| ACG | [svipaiai.com](https://ai.pricememo.cn/shops/acg-faka-4f9fc4f8c0c36c56e9e72331) | 200 / 9 项，首项 stock_state=4 |
| ACG | [www.aisubmart.com](https://ai.pricememo.cn/shops/acg-faka-bfb8ec260f73d78f03b8cc0f) | 200 / 9 项，首项 stock_state=4 |
| ACG | [www.aiyu.store](https://ai.pricememo.cn/shops/acg-faka-9e32d299b49edb56af39c480) | 200 / 9 项，首项 stock_state=4 |
| ACG | [xyfy.vvae.cn](https://ai.pricememo.cn/shops/acg-faka-edc0d10ca47e6e8c3e9aa03f) | 200 / 9 项，首项 stock_state=3 |
| ACG | [yufenggpt.com](https://ai.pricememo.cn/shops/acg-faka-41781614b4072af505c4542d) | 超时，待首探 |
| Dujiao-Next | [burstpro-ai.online](https://ai.pricememo.cn/shops/dujiao-next-8e2748d5c426e55f947c) | 200 / 6 项，首项 guest |
| Dujiao-Next | [cccrad.uk](https://ai.pricememo.cn/shops/dujiao-next-327d74ba90f0128d63b8) | 200 / 7 项，首项 guest |
| Dujiao-Next | [ccdawang.win](https://ai.pricememo.cn/shops/dujiao-next-df9a6bca38b3b1c75115) | 超时，待首探 |
| Dujiao-Next | [kapay.shop](https://ai.pricememo.cn/shops/dujiao-next-89428f9bca6c4491147b) | 200 / 3 项，首项 guest，缺最小购买量 |
| Dujiao-Next | [knave.asia](https://ai.pricememo.cn/shops/dujiao-next-efdfcc5a52e7e461edcc) | 200 / 9 项，首项 member |
| Dujiao-Next | [lemon-watermelon.com](https://ai.pricememo.cn/shops/dujiao-next-219e9d3cb9b741c396c2) | 200 / 5 项，首项 guest |
| Dujiao-Next | [novaaishop.top](https://ai.pricememo.cn/shops/dujiao-next-4c08bd4c97c42fa3b576) | 200 / 1 项，首项 guest |
| Dujiao-Next | [nycto.store](https://ai.pricememo.cn/shops/dujiao-next-52db5c3175485ffc23f6) | 200 / 9 项，首项 member |
| Dujiao-Next | [ouvg.top](https://ai.pricememo.cn/shops/dujiao-next-9e553a1d85463d27e1ac) | 超时，待首探 |
| Dujiao-Next | [payforgpt.com](https://ai.pricememo.cn/shops/dujiao-next-0eb674fd55e0ce60d15f) | 超时，待首探 |
| Dujiao-Next | [shitaistore.com](https://ai.pricememo.cn/shops/dujiao-next-07f989c5ca615b39e09c) | 200 / 12 项，首项 guest |
| Dujiao-Next | [shop.aictk.shop](https://ai.pricememo.cn/shops/dujiao-next-5d233aa772fee20566e7) | 200 / 3 项，首项 guest |
| Dujiao-Next | [shop.txyxt.dpdns.org](https://ai.pricememo.cn/shops/dujiao-next-04eb0639f2979eae1c99) | 超时，待首探 |
| Dujiao-Next | [shop.xujunjiong.cc](https://ai.pricememo.cn/shops/dujiao-next-c499f98a40a1e383a85d) | 超时，待首探 |

## 仅完成初筛、未登记的公开网页

[目录](https://ai.pricememo.cn/shops?source_platform=independent)另有 17 个非现有源、以 Schema.org 标注的独立域名。本次仅核对公开入口，未确认支持单次服务器端关键词过滤，不能把整站 HTML 或结构化标记当作搜索 API。

- 入口 200，未确认可复用接口：dgtsell.com、xingbao-ai.shop、getvip.pro、ycloudshop.com、buffget.com、zhangsan.link、shop.callai.one、cowboilabs.xyz、www.chong-zhen.com、ai0662.cc.cd、guguji.cc.cd、gpt.ybkjs.top、purchase.nova-shop.work。
- 入口 403：lufeiai.shop；入口超时：needgpt.cn、shop.anagnoraxis.com、chong.nerver.cc。

因此，仅计有域名的独立初筛对象为 29 + 2 + 17 = 48 个（含两个旧 HTML 域名，扣除后新增 46 个）。能登记的是 29 个协议候选而非 48 个可用源，未达到新增 40 家接入目标。

### 补充核验：另一组公开目录和项目清单

- [AI 比价站点地图](https://www.aibijia.vip/sitemap) 的 [Dujiao-Next 店铺档案](https://www.aibijia.vip/shops/agc-49) 明示原站为 `zhang520.store`。按相同单关键词规则探测公开商品接口，HTTP 503，未登记。
- [PriceAI 自建店铺目录](https://priceai.club/shops) 不区分具体模板。查阅 `nb985.com`、`faka.getmodel.net`、`electagpt.com`、`youneed.fun`、`faka.anligpt.com` 的公开首页（HTTP 200），未取得现有匿名关键词协议的明确依据；未尝试猜测路径，未登记。另核对 `shop.goodshopit.online` 的公开商品链接，存在公开详情页不等于存在适配的过滤接口，未登记。
- 开源采集器 [aizhangdaye_scraper 的示例配置](https://github.com/01stu/aizhangdaye_scraper/blob/master/config/sources.example.json) 只含占位域名，不能作为现网店铺证据。
