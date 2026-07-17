# 第三周 Day 15 验收

> 日期：2026-07-15
> 状态：完成

## 实现结果

- 创建 `ios/MemoLens/MemoLens.xcodeproj`、共享 Scheme、App/Unit/UI Test 三个 target。
- 建立首页、问答、日记、记忆、设置五个导航入口；首页保留 `Asset → Event → Diary → Memory` 主链路表达。
- API Base URL 由 target build setting 注入显式 Info.plist，View 与 APIClient 不包含环境地址常量。
- Codable DTO 覆盖 Asset、QA、Event、Timeline、Diary、Search、Memory Answer、Provider、Health 和统一 Error envelope。
- URLSession 客户端支持 async/await、请求超时、Task/URLSession 取消映射、HTTP 状态和后端 `retryable` 错误映射。
- Mock 页面展示引用、置信度、日记来源以及可重试错误；Day 16 前不冒充真实 iOS API 联调。

## 自动化验收

在 iPhone 17 Pro / iOS 26.5 Simulator 运行：

- Codable/网络单元测试 6 项：snake_case QA、Event 日期与 sequence edge、请求编码、Diary 可空标题与段落位置、URLSession 成功响应、503 可重试错误。
- UI 测试 1 项：启动 App，依次访问问答、日记、记忆、设置，并验证可重试错误展示。
- 总计 7/7 通过，0 failed，0 skipped。
- App 已通过 `simctl install` 与 `simctl launch` 实际安装启动，进程 bundle ID 为 `com.joshualiu.MemoLens`。

![MemoLens Day 15 模拟器首页](assets/day15-home.png)

## 真实问题与修复

首次测试宿主启动崩溃：自动生成的 Info.plist 没有保留自定义 `MEMOLENS_API_BASE_URL`，`AppEnvironment` 按设计 fail-fast。最终改用显式 Info.plist，并由 `MEMOLENS_API_BASE_URL` build setting 注入；修复后测试宿主、App 启动和 UI 测试均通过。

## 边界

Day 15 只完成工程骨架、DTO、网络基础设施和 Mock UI。PhotosPicker、multipart 上传、真实 `/assets`/`/qa`、缩略图引用回看、重试进度属于 Day 16，尚未表述为已实现。
