# 第三周 Day 17 验收

> 日期：2026-07-15
> 状态：完成

## 实现结果

- 日记页支持从 `PhotosPicker` 选择 3～8 张图片，展示本地预览、逐图进度和总进度；图片准备与 Day 16 共用 `PhotoSelection.swift`。
- 生成状态机真实调用 `/api/v1/assets`、`/api/v1/events/extract`、`/api/v1/events/timeline` 和 `/api/v1/diaries/generate`，界面分别显示上传、Event 抽取、时间线和写作阶段。
- 用户可选择 natural、minimal、english 三种风格并提供补充信息；重新生成复用已完成的 Asset、Event 和 Timeline，不重复制造上游记录。
- 失败状态记录发生在 generation 还是 save；可重试 Provider/网络错误分别恢复生成或保存。Unit test 模拟 Diary 阶段首次 503，确认重试只再次调用 Diary，不重新上传或抽取。
- Event 时间线显示 activity、visible facts、uncertainty、时间或“顺序未知”，并可点按每个 source Asset 回看原图。
- Diary 标题和每个段落均可编辑；`PATCH /api/v1/diaries/{id}` 保存后以服务端记录刷新 UI，段落的 Event/Asset 引用保持不变。客户端显式编码 `title: null`，支持清空标题。
- 选择和请求继续使用 generation guard，旧的照片加载、生成或保存任务不能覆盖新状态。

## EXIF 时间与隐私边界

首次 Live 验收发现所有 Asset 的 `captured_at` 为空，Timeline 降级为 `unknown`。根因有两层：客户端 UIImage 重编码默认丢元数据；标准 JPEG 的 `DateTimeOriginal` 位于 nested EXIF IFD，而后端只读取顶层 tag。

最终修复：

- iOS 使用 ImageIO 重编码，只复制 `DateTimeOriginal`、`DateTimeDigitized` 和 TIFF `DateTime`，明确不复制 GPS 或其他原始元数据。
- 后端除顶层 EXIF 外，读取标准 `ExifTags.IFD.Exif` 中的 36867/36868。
- Unit test 确认拍摄时间保留而 GPS 被移除；后端新增 nested EXIF 上传回归。
- 8 图 Live Integration 确认全部 `AssetResponse.capturedAt` 非空，Timeline 为 `asset_exif` 且具有 `timelineTime`。

## 自动化验收

在 iPhone 17 Pro / iOS 26.5 Simulator 上：

- 常规 `MemoLens` Scheme：18 项中 16 passed、0 failed、2 skipped。两条 skip 是明确依赖本地 FastAPI 的 Day 16/17 live integration。
- Day 17 `MemoLensLiveIntegration`：1 passed、0 failed、0 skipped。
- FastAPI access log：8 次 `POST /api/v1/assets` 均为 201；`POST /events/extract`、`POST /events/timeline`、`POST /diaries/generate` 和 `PATCH /diaries/{id}` 均为 200。
- 后端 182 项 pytest 全部通过；`ruff check backend eval` 通过；Info.plist、Xcode project 和共享 Scheme 结构检查通过。

## 边界

- Live Integration 使用 Mock Provider，验证 8 图上传、EXIF 时间、Asset → Event → Timeline → Diary、持久化、引用和编辑保存，不代表 MiniCPM-V 的真实日记质量。
- 自动化没有操纵系统 PhotosPicker 的跨进程照片网格；UI test 验证入口与最小数量门，Unit test 验证状态机，系统点选与引用回看的人工作业留到 Day 21 录屏。
- 记忆页和 Provider 设置仍是 Mock/固定展示，属于 Day 18，未提前计入本次完成范围。
