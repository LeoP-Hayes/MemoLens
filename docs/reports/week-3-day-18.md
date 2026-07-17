# 第三周 Day 18 验收

> 日期：2026-07-15
> 状态：完成

## 实现结果

- 设置页可校验并保存 API Base URL；地址只允许无账号密码的 `http/https` URL，保存后由 `AppEnvironment` 在下次启动使用。
- Provider 与模型来自后端 `GET /api/v1/providers`，客户端不伪造可修改的 Provider 下拉框；`POST /api/v1/providers/test` 执行真实 healthcheck，并沿用统一错误 envelope 展示认证、超时、限流和不可用错误。
- 错误 Key 通过稳定的 `provider_auth_failed`、HTTP 502、`retryable=false` 合同识别。后端测试和 iOS URLSession/ViewModel 测试均确认错误中不出现 Key 或 `secret`。
- 当前请求链路的 Provider、模型和 API Key 都由后端环境管理，iOS 不接收 BYOK，因此没有把未使用的 Key 写入 `UserDefaults`。界面明确说明未来若引入客户端 BYOK，只能使用 Keychain。
- 图片质量提供省流、均衡、高清三档，分别实际控制上传前最大边与 JPEG 压缩率；设置通过 `AppStorage` 保存，并在下一次选择图片时生效。拍摄时间白名单和 GPS 移除策略保持不变。
- 月预算设置作为本地提醒阈值保存；界面从 `GET /api/v1/usage/summary` 展示真实调用、缓存命中和估算成本，并明确不把客户端阈值描述成服务端硬限流。
- 记忆页使用新增的 `GET /api/v1/memory/events` 浏览最近 100 条持久化 Event，按业务时间或创建日期分组；搜索继续调用 `POST /api/v1/memory/search`，并可显式调用索引重建。
- Event 详情展示事实、不确定项、时间和来源数；每个来源通过 `GET /api/v1/assets/{id}` 跳转到文件名、类型、尺寸、大小、拍摄时间、处理状态、Asset ID 与 SHA-256 元数据。

## 来源查看边界

后端当前没有经过认证的原始文件或缩略图下载 API。Day 18 因此只实现真实的 Event → Asset 元数据跳转，不在客户端拼接磁盘路径，也不伪造远端图片预览。受控缩略图/原图查看作为 `OPEN-010` 单独评估。

## 自动化验收

- iPhone 17 Pro / iOS 26.5 常规 `MemoLens` Scheme：24 项中 21 passed、0 failed、3 skipped。三条 skip 是明确依赖本地 FastAPI 的 Day 16、17、18 live integration。
- `MemoLensLiveIntegration`：23 passed、0 failed、0 skipped，其中 Day 18 测试自己上传 3 张合成 JPEG，完成 Event 抽取、Provider 配置读取、usage 读取、Provider healthcheck、Event 浏览、索引重建、搜索和 Asset 来源读取。
- Day 18 FastAPI access log 对应：3 次 `POST /api/v1/assets` 为 201；`POST /events/extract`、`GET /providers`、`GET /usage/summary`、`POST /providers/test`、`GET /memory/events`、`POST /memory/index/rebuild`、`POST /memory/search` 和 `GET /assets/{id}` 均为 200。
- 后端 184 项 pytest 全部通过；`ruff check backend` 通过；Info.plist 和 Xcode project 的 plist 结构检查通过。

## 验收结论与边界

- 配置保存：服务地址、图片质量和预算具有持久化路径；Provider/模型如实读取服务端配置。
- 错误 Key：后端故障注入和 iOS 解码/ViewModel 均识别 `provider_auth_failed`，但本次 Live 使用 Mock Provider，不宣称真实错误 Key 被发送到第三方服务。
- 历史搜索与来源：真实 Simulator → FastAPI 链路已从合成素材生成 Event，随后可浏览、重建、搜索并读取其 Asset 来源元数据。
- Live Integration 使用 Mock Provider，只证明客户端、API、数据库、索引和引用闭环，不代表 MiniCPM-V 的视觉语义质量。
