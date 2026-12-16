# 国内会员游客源核验（PR #11）

2026-12-16，DIY 站采用公网匿名 GET，未登录、未尝试提取站点密钥，不跟随重定向。
发现线索：[卡券导航网](https://www.hkqhub.com/)、[券上比](https://quanshangbi.com/sites)。
仅根据商城本身的响应核实模板和搜索端点，不以导航站转载内容作为报价。
未访问 Azure；地域、时段差异仍可能影响结果。

原有 `vip.cccsup.com`、`vip.dayu22.cn`、`vip.wyhao68.cn`、`shop.yikequanyi.com`
在下列访客关键词请求中均返回 HTTP 200、业务码 400、无商品列表。
**未证实任何可免签查询**。保留原有各站独立的 `*_SIGN_KEY` 注入，不尝试降级至无筛选接口。

新增以下 10 个**可选候选**。各首页 HTTP 200，存在 `/template/front/diy/static/js/` 入口。
同一关键词请求全部返回 HTTP 200、业务码 400、签名提示，**没有可核验的匿名报价**。
其中 `by.ve2.cn` 首次返回 503，间隔后重试一次得上述响应。未将同名万屿站 `shop.iwany.top` 重复计入。
下表证明的是协议和模板特征，不意味着有货、价格有效、可购买或已获授权。

| 配置前缀 | 公开入口 | 首页标题摘要 |
|---|---|---|
| DBCARD | https://www.dbcard.cn/ | DB数卡 |
| SSMVIP | https://www.ssmvip6.top/ | 迅捷权益 |
| LCSUP | https://vip.lcsup.com/ | 乐辰数卡 |
| TIANYSUP | https://www.tianysup.com/ | 天易数卡 |
| GOUYIN | https://by.ve2.cn/ | 购印权益 |
| ABC101 | https://abc.101s.cc/ | ABC数卡 |
| SUIXIN | https://www.suixin.vip/ | 随心充 |
| WANYU | https://vip.wanyuw.top/ | 万屿数卡 |
| KAMI10 | https://10.10kami.com/ | 亿创权益 |
| VXES | https://vip.vxes.cn/ | 权益数卡 |

匿名核验使用现有 DIY 查询结构：`GET /front/goods/goods_list`，
`keyword=爱奇艺`、`sort_type=1`、`page=1`、`limit=12`，
`sort`、`pcategory_id`、`category_id`、`gcategory_id` 留空。

## 启用及退场

- 默认关闭。仅在确认游客人民币显示售价、取得可用签名配置后，
  按 `.env.example` 同时设置该站的 `<前缀>_URL` 与 `<前缀>_SIGN_KEY`。不支持跨域或共享密钥回退。
- 首轮仅探测一次“爱奇艺”。不带登录态、不加载整站，访客页无有效候选或不按关键词过滤时不接纳；
  403、404、超时、无效格式等沿用 `probe_unavailable` 持久禁用，429/5xx 等待后续轮次。
- 通过后按站每天一轮，逐词第一页，沿用 5 秒间隔与每轮 50 次总请求上限（包括重试）。
  15 个日常关键词外，新候选增搜 115 网盘、喜马拉雅、百度文库、美团、饿了么、滴滴。
  B 站别名只在本地验词。只复用原 DIY 明确绑定，其余由现有审核规则处理，不推断任何缺失价格。
- 离线测试覆盖激活、失败持久化、第二天多词搜索、原始来源与访客报价入库。测试样本非线上报价。

## KKAM 类公开直充商城

以表单 POST `/inside/getGoods`（`NowPage=1`、`EveryPage=20`、`keyWord` 逐词查询）进行公开游客验证。
未带站点登录态或签名。爱奇艺首屏：`ax.kkam.cn`、`wantong.kkam.cn`、`dong.im01.cn`
各有 20 条包含对应词、非空 Gid、正 SalePrice 的记录。此为协议级样本量，不是最终合规报价量。
`kyx.qqluzuan.com` 返回 HTTP 200 但无可用列表，未纳入。`xmsup.cn` 未能从入口确认协议，未试投。

第二词“百度网盘”核对同库关系。下表对各站首屏正价且命中关键词的记录，按 (Gid, Name) 成对比较：

| 站点 | AllCount | 首屏 | 与 vip.kkam.cn 重合 | 与 xmang.cc 重合 | 处理 |
|---|---:|---:|---:|---:|---|
| vip.kkam.cn | 46 | 20 | 20 | 0 | 原站 |
| xmang.cc | 19 | 19 | 0 | 19 | 原站 |
| ax.kkam.cn | 46 | 20 | 20 | 0 | 同目录备选，未注册 |
| wantong.kkam.cn | 46 | 20 | 20 | 0 | 同目录备选，未注册 |
| dong.im01.cn | 26 | 20 | 0 | 0 | 新增 kbb_dong，默认启用首探 |

ax、wantong 虽与主站逐项价格有差异，但产品 ID 及名称全部重合，不应作为独立渠道重复计权。
dong 与原两站的 Gid 交集均为 0；这只表明本次可见目录不同，不推断上游供货关系。
`KBB_DONG_URL` 可留空禁用。首探只有一次爱奇艺搜索，正式轮次保留 KKAM 的 25 次总预算，
包括重试。标题没有命中检索词或别名、首屏超 20 条、响应不含 goodsList 都不视为有效查询。
