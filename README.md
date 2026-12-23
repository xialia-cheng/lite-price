<p align="center">
  <img src="app/src/main/res/mipmap-xxxhdpi/ic_launcher.png" width="144" height="144" alt="简比价应用图标">
</p>

<h1 align="center">简比价 · LitePrice</h1>

<p align="center">
  自用轻量的 Android 比价应用，汇总 AI 订阅、中转倍率、会员与学生权益的公开价格。<br>
  邀请制使用，不接广告，不绕过登录墙。
</p>

<p align="center">
  <strong>说明</strong>：本项目目前处于小范围自用内测阶段，仅支持一次性内测邀请码注册，暂不对外公开开放注册或发放邀请码。
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Kotlin-7652a4?logo=kotlin&amp;logoColor=white" alt="Kotlin">
  <img src="https://img.shields.io/badge/Jetpack%20Compose-4d669a?logo=jetpackcompose&amp;logoColor=white" alt="Jetpack Compose">
  <img src="https://img.shields.io/badge/Android-8.0%2B-38765e?logo=android&amp;logoColor=white" alt="支持 Android 8.0 及以上版本">
</p>

<p align="center">
  <a href="https://github.com/xialia-cheng/lite-price/releases/latest"><strong>下载 APK</strong></a> ·
  <a href="#免责声明">免责声明</a> ·
  <a href="#功能">功能</a> ·
  <a href="#项目结构">项目结构</a> ·
  <a href="#从源码构建">从源码构建</a>
</p>

---

## 免责声明

> **本项目完全公益免费，如有侵权，会立刻删除。**

- 本项目是非营利的个人自用项目，不收取任何费用，不接广告，不提供任何商品售卖或购买跳转。
- 应用内展示的第三方名称、图标与价格信息均来自公开页面，相关商标与内容的权利归各自权利人所有，仅用于比价信息展示，不代表与任何品牌或商家存在关联、合作或授权关系。
- 若你认为本项目展示的内容侵犯了你的合法权益，请通过 [GitHub Issues](https://github.com/xialia-cheng/lite-price/issues/new) 联系我们。核实后会立刻删除相关内容。

## 功能

- **订阅比价**　AI 订阅与会员服务的公开报价、30 天史低与价格图谱。
- **中转倍率**　中转站倍率榜与双向换算计算器。
- **官方原价**　官方地区原价与汇率换算参考。
- **学生权益**　高校教育权益库。
- **生活优惠**　限时活动与生活优惠线索，仅作参考。
- **收藏与订单**　收藏价差、实付订单与质保记录。
- **数据源测速**　数据源在线状态与延迟。
- **本地密钥**　本地加密保存密钥。

## 项目结构

- `app/`　Android 客户端（Kotlin / Jetpack Compose），应用 ID 为 `com.xialia.liteprice`。
- `server/`　FastAPI + SQLite 服务端与采集任务，说明见 [server/README.md](server/README.md)。
- `docs/`　接口契约 [openapi.yaml](docs/openapi.yaml)、[决策记录](docs/决策记录.md) 与 [发版说明](docs/发版.md)。

## 下载

打开 [GitHub 最新发布](https://github.com/xialia-cheng/lite-price/releases/latest)，在 **Assets** 中下载 `APK`。应用支持 **Android 8.0（API 26）及以上版本**。

## 从源码构建

使用 Android Studio 打开仓库根目录，或在配置好 `ANDROID_HOME` 和 JDK 17 的环境运行：

```sh
./gradlew :app:compileDebugKotlin
./gradlew :app:testDebugUnitTest
```

正式签名与发布流程见 [docs/发版.md](docs/发版.md)。

## 联系

- Issues：[github.com/xialia-cheng/lite-price/issues](https://github.com/xialia-cheng/lite-price/issues)
- Releases：[github.com/xialia-cheng/lite-price/releases](https://github.com/xialia-cheng/lite-price/releases)
