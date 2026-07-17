# 第三周 Day 16 验收

> 日期：2026-07-15
> 状态：完成

## 实现结果

- 问答页接入系统 `PhotosPicker`，支持单图或最多 12 张多选；系统照片在客户端转为最长边 2048、quality 0.88 的 JPEG，兼容后端 JPEG 合同并限制上传体积。
- 本地预览保留在客户端；上传成功后的 `AssetResponse` 与本地图片关联，QA citation 可点按回看对应原图与 evidence。
- `URLSessionAPIClient` 增加 multipart `file` 字段上传，通过 `URLSessionTaskDelegate` 回传字节进度；ViewModel 同时展示逐图和总体进度。
- 取消会终止当前 Task；重试只重新上传失败/未完成图片，已经成功的 Asset ID 继续复用。后端若按 hash 返回重复 Asset，客户端在提交 QA 前保持顺序去重，避免重复 ID 触发 422。
- `/api/v1/qa` 使用已有 snake_case `QARequest`；结果展示 answer、confidence、uncertainty、provider/model 证据字段和 citation 缩略图。
- 后端 error envelope 继续优先；无 envelope 的 413、415、429、502、503、504 也有稳定中文提示，其中 429/502/503/504 可重试，413/415 要求用户更换输入。
- 选择和请求各有 generation guard，快速重选、取消后立即重试时，旧异步任务不能覆盖新状态。

## 自动化验收

在 iPhone 17 Pro / iOS 26.5 Simulator 上：

- 常规 `MemoLens` Scheme：14 项中 13 passed、0 failed、1 skipped。skip 是明确依赖本地 FastAPI 的 live integration；其余覆盖 multipart body/header/201 解码、上传完成进度、错误码、DTO、成功 Asset 重试复用和 Day 16 问答入口 UI。
- `MemoLensLiveIntegration` Scheme：1 passed、0 failed、0 skipped。测试生成两张不同 JPEG，FastAPI 日志确认 `POST /api/v1/assets` 两次均为 201，单图和多图 `POST /api/v1/qa` 两次均为 200；客户端断言返回 citation 集合与上传 Asset ID 一致。
- 后端 181 项 pytest 全部通过；`ruff check backend eval` 通过；Info.plist 与 Xcode project 结构检查通过。

## 真实问题与修复

第一次尝试仅在 `xcodebuild` shell 前设置环境变量，命令退出 0，但 `.xcresult` 显示 live test 实际被 skip；XCTest runner 没有继承该 shell 环境。最终增加共享 `MemoLensLiveIntegration` Scheme，并令 TestAction 使用自身固定、仅本地回环的环境配置。重跑后 `.xcresult` 为 1 passed / 0 skipped，FastAPI 同时记录四个真实请求。详见 `ISSUE-20260715-008`。

## 边界

- Live integration 使用 Mock Provider，验证 iOS 图片准备、multipart/JSON、Asset 持久化、单图/多图请求和 citation ID 闭环，不宣称 MiniCPM-V 的真实图片理解质量。
- 自动化没有操纵系统 PhotosPicker 的跨进程照片网格；UI test 验证问答入口与禁用状态，Unit test 验证选择数据准备和状态机，系统点选与引用回看的人工烟测留到 Day 21 端到端录屏。
- 日记页和记忆页仍是 Mock；Event → Timeline → Diary 的 iOS 主流程属于 Day 17，未提前计入本次完成范围。
