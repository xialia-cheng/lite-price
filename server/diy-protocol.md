# DIY 目录协议核对

适用来源：`cccsup`、`dayu`、`wyhao68`、`yike`。当前四个源保持停用；只验证了公开静态代码和离线解析，没有发送签名 POST。

- 四站入口脚本的公共请求拦截器设置 `Sign`。时间戳是对 Unix 秒四舍五入所得的十进制字符串，拼在签名尾部，不另发时间戳头。有登录 token 的浏览器会另加 Authorization，采集器不使用该路径。CCCSUP 的公共 HTTP 客户端对对象请求体使用 UTF-8 JSON。
- [CCCSUP 入口](https://vip.cccsup.com/template/front/diy/static/js/app.30a45d19.js) 声明 `POST /front/diy/goods/index`，函数直接转发调用方传入的对象；单凭这一声明不能确认它支持关键词。
- [CCCSUP 分类搜索模块](https://vip.cccsup.com/template/front/diy/static/js/chunk-55213243.cdb293b5.js) 将关键词交给 `GET /front/goods/goods_list`，而非上述 POST。模块用 `data.list` 展示 `goods_name`、`goods_price`、`stock_num`，公开详情页为 `/goods?id=<id>`。离线夹具测试了这类字段，不把 GET 的结构冒充 POST 抓包。

## 假设与验收样本

待验证：指定的 POST 接收非空关键词和固定的首页分页，并返回对应商品，而不是首页区块或全量商品。需 **一条匿名浏览器成功抓包**：方法、路径、Content-Type、完整请求体、Sign（可仅留字段名及尾部时间戳）、状态码及响应外层和一条脱敏商品；不要保存 Cookie、Authorization 或站点 KEY。若 POST 没有关键词、返回首页区块、忽略关键词，或者浏览器没有发该 POST，均不启用它。若现场观察与 JavaScript 的字段名、时间单位或响应结构不同，以可复核抓包为准。

签名算法可用合成输入复核（不代表服务器已接受请求）：KEY=`demo-key`，Unix 秒 `1800000000.5` → 尾部 `1800000001` → `938022213d81ee81145c0debd647d9791800000001`。确认接入时从环境注入密钥，不把站点密钥放进仓库。只允许非空关键词和首页，按现有游客源规则执行每日一轮、同域间隔至少 5 秒和含重试不超过 50 次。
