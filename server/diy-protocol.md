# DIY 游客分类搜索

CCCSUP、Dayu、WYHAO68、Yike 只使用固定同域 `GET /front/goods/goods_list`，不请求 `POST /front/diy/goods/index`，不从网页下载或猜测密钥。

- [CCCSUP 分类页脚本](https://vip.cccsup.com/template/front/diy/static/js/chunk-55213243.cdb293b5.js) 的非空搜索词首屏参数是 `keyword`、`sort_type=1`、`sort=`、`page=1`、`limit=12`、`pcategory_id=`、`category_id=`、`gcategory_id=`。采集器只用国内商品关键词白名单，不分页，不接受 `COLLECTOR_PARAMS` 覆盖。不携带 Cookie、Authorization，且不跟随重定向。
- [CCCSUP 入口脚本](https://vip.cccsup.com/template/front/diy/static/js/app.30a45d19.js) 的公共请求拦截器设置 `Sign`：Unix 秒四舍五入为 10 位十进制字符串，拼在摘要尾部；不再发送独立时间戳头。每次发送前（含重试）重算。合成向量（非线上抓包）：KEY=`demo-key`、Unix 秒 `1800000000.5` → `938022213d81ee81145c0debd647d9791800000001`。
- 成功响应使用 `code: 200` 和 `data.list`；合规商品采用公开 `goods_price`，按 ID 去重，不以会员价、批发价替代，凭据类仍不保留购买链接。
- 部署从独立环境变量注入 `CCCSUP_SIGN_KEY`、`DAYU_SIGN_KEY`、`WYHAO68_SIGN_KEY`、`YIKE_SIGN_KEY`；不要将真实值写入仓库、`COLLECTOR_PARAMS` 或日志。旧 .env 中的空 `*_URL` 会覆盖默认地址；需要启用时删掉该空值或填写新的完整 GET 地址，然后重建服务。要明确关闭某站，保留空 URL。
- 每站按上海自然日最多 1 轮，同域间隔至少 5 秒，含重试总计不超过 50 请求；429/5xx 有界退避，不重试 400/404/401/403。缺密钥、签名/协议拒绝或校验页走原有熔断告警（至少 24 小时暂停），不发替代请求。
- 验证为离线 fixture 和 MockTransport：固定查询、签名时间、空结果继续、重复 ID、公开链接、凭据拦截、每日预算、403 熔断、缺密钥零请求。没有用实际站点密钥发请求；部署后仍需核对单轮线上采集结果。
