# MemoLens iOS

第三周 SwiftUI 客户端位于 `ios/MemoLens`，最低部署目标为 iOS 18。服务地址由 target build setting `MEMOLENS_API_BASE_URL` 注入 Info.plist，不写死在 View 或网络业务代码中。

## 打开工程

```bash
open ios/MemoLens/MemoLens.xcodeproj
```

默认 Scheme 为 `MemoLens`，已在 iPhone 17 Pro / iOS 26.5 Simulator 验证。

## 命令行测试

```bash
xcodebuild \
  -project ios/MemoLens/MemoLens.xcodeproj \
  -scheme MemoLens \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro,OS=26.5' \
  -derivedDataPath /tmp/MemoLensDerivedData \
  test CODE_SIGNING_ALLOWED=NO
```

测试包括 API 地址安全校验、Codable snake_case/date 合同、Event sequence edge、Diary 段落引用与显式空标题、multipart 上传、EXIF 时间保留/GPS 移除、失败阶段续跑、编辑保存、Provider 错误 Key 合同、图片质量持久化、记忆浏览/搜索，以及五页导航和 Day 16～18 入口 UI。常规 Scheme 会显式跳过三条需要本地 FastAPI 的 live integration。

## Live API 集成测试

先以 Mock Provider 在固定测试端口启动后端：

```bash
MEMOLENS_DATA_DIR=/tmp/memolens-day16-live \
MEMOLENS_PROVIDER=mock \
.venv/bin/uvicorn app.main:app \
  --app-dir backend --host 127.0.0.1 --port 18080
```

另一个终端运行独立 Scheme：

```bash
xcodebuild \
  -project ios/MemoLens/MemoLens.xcodeproj \
  -scheme MemoLensLiveIntegration \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro,OS=26.5' \
  -derivedDataPath /tmp/MemoLensLiveIntegration \
  test CODE_SIGNING_ALLOWED=NO
```

Live Scheme 会启用三条真实本地测试：Day 16 用两张合成 JPEG 验证单图/多图 `/qa` citation；Day 17 用八张带不同 EXIF 时间的合成 JPEG 验证 `/assets → /events/extract → /events/timeline → /diaries/generate → PATCH /diaries/{id}`；Day 18 用三张合成 JPEG 验证 Provider/usage、Event 浏览、索引重建、搜索和 Asset 来源元数据。它不读取仓库私有图片，也不评估真实模型语义质量。

## Day 21 Candidate Demo

`MemoLensCandidateDemo` Scheme 专门验证系统 PhotosPicker 到真实本地 Mock API 的 UI 闭环。应使用专用或确认不含私人素材的 Simulator，只导入 `demo_assets/public/` 中至少三张脚本生成卡片；不要在含个人图库的 Simulator 上按索引运行。然后在 `127.0.0.1:8000` 启动 Mock 后端：

```bash
xcrun simctl addmedia booted \
  demo_assets/public/01-arrival.jpg \
  demo_assets/public/02-notes.jpg \
  demo_assets/public/03-coffee.jpg

MEMOLENS_DATA_DIR=/tmp/memolens-day21-ui \
MEMOLENS_PROVIDER=mock \
MEMOLENS_MODEL_ID=mock-day21-ui \
.venv/bin/uvicorn app.main:app \
  --app-dir backend --host 127.0.0.1 --port 8000
```

另一个终端运行：

```bash
xcodebuild \
  -project ios/MemoLens/MemoLens.xcodeproj \
  -scheme MemoLensCandidateDemo \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro,OS=26.5' \
  -derivedDataPath /tmp/MemoLensCandidateDemo \
  -only-testing:MemoLensUITests/MemoLensUITests/testDay21SyntheticPhotosPickerQuestionAndDiaryCandidate \
  test CODE_SIGNING_ALLOWED=NO
```

该测试会通过 PhotosPicker 的 `PXGGridLayout-Info` 语义网格选择 1 张合成图完成带引用 QA，再选择 3 张合成图完成 Event → Timeline → Diary，并在 UI 中确认 Mock 模型、Event 和可编辑日记。常规 Scheme 未设置 Candidate 环境变量，因此该条测试会显式 skip；测试代码不访问 `pictures/`，运行者仍需保证目标 Simulator 只含允许使用的合成素材。

## 当前代码结构

- `AppEnvironment.swift`：校验构建配置或 `UserDefaults` 中的 API Base URL；设置覆盖在下次启动生效，非法地址回退到构建配置。
- `APIModels.swift`：与 FastAPI schema 对应的 Codable DTO 和统一 JSON 日期/key 策略。
- `APIError.swift`：稳定的网络、解码、取消、后端 error envelope 和 413/415/429/502/503/504 fallback 映射。
- `APIClient.swift`：可注入 URLSession 的 async/await 客户端，以及带 task delegate 进度的 multipart 上传。
- `PhotoSelection.swift`：问答/日记共用的图片准备；限制最长边、保留 EXIF 拍摄时间并明确移除 GPS。
- `QuestionView.swift`：PhotosPicker、图片 JPEG 规范化、预览、上传/QA 状态机、取消/重试、引用原图回看。
- `DiaryView.swift`：3～8 图上传、Event/Timeline/Diary 阶段状态机、四种风格、用户补充、段落引用、编辑与保存。
- `Day18View.swift`：设置持久化、服务端 Provider/模型/usage、连接测试、日期 Event 列表、混合搜索和 Asset 来源详情。
- `RootView.swift`：首页、问答、日记、记忆、设置导航；五个页面均已接到真实实现。

Provider、模型和 API Key 当前由后端环境配置，iOS 不接收 BYOK；客户端只保存服务地址、图片质量和预算提醒。后端尚未提供受控原图下载路由，因此记忆来源页展示真实 Asset 元数据而非伪造远端预览。
