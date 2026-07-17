# 第三周 Day 21 验收

> 日期：2026-07-16
> 状态：功能候选门禁完成；首次公开/脱敏文件确认、commit 和 tag 待完成

## 后端与最小评测

全量后端 192 项 pytest 和 `ruff check backend scripts eval` 通过。`eval/run_day19_eval.py` 使用同一 25 条 fixture 重跑：22/22 自动项通过，schema/citation/refusal 均为 `1.0`，公开脱敏真实 v7 仍为 21 supported / 4 partial / 0 unsupported。本轮没有读取或上传私有图片。

## Docker、缓存和错误路径

使用独立 `memolens-day21` project、端口 18021 和空命名卷构建 Mock 后端。Build 全部命中 Day 20 缓存，无新增网络依赖失败。新增 `scripts/verify_mvp_candidate.py` 连续执行两次：

```json
{
  "asset_deduplications": 3,
  "cache_hits": 1,
  "flows": 2,
  "stable_error_contracts": 4,
  "status": "passed",
  "usage_calls": 8,
  "usage_tokens": 0
}
```

两次流程均实际覆盖 Asset、QA、Event、Timeline、Diary、Memory Index/Search/Answer。第二次 3/3 Asset 通过 SHA-256 去重，重复 QA 命中 cache。错误合同覆盖：Asset 不存在 404、Event 数量非法 422、QA 引用不存在 404、损坏/非法图片 415；响应均保持 `code/message/retryable` envelope。

## iOS 常规与 Live 回归

环境门禁：Xcode 26.6、Swift 6.3.3、iOS 26.5、已启动 iPhone 17 Pro Simulator 全部可用。第一次沙箱内 `simctl` 因无权连接 CoreSimulatorService 失败；在允许访问本机 Simulator 后立即通过，属于执行权限而非工程错误。

2026-07-16 在隔离的 `MemoLens-Day21-Candidate` iPhone 17 Pro / iOS 26.5 Simulator 上复验：常规 `MemoLens` Scheme 的 Unit tests 为 20 passed / 3 个 live integration 显式 skipped，UI tests 为 1 passed / 1 个 Candidate 显式 skipped，合计 21 passed / 4 skipped / 0 failed。

`MemoLensCandidateDemo` 实际通过 1 passed / 0 skipped / 0 failed（35.332 秒），不再只记录 `build-for-testing`。测试只在新建的隔离 Simulator 导入 `demo_assets/public/01-arrival.jpg`、`02-notes.jpg` 和 `03-coffee.jpg` 后运行：单图 PhotosPicker → multipart `/assets` → `/qa` citation，再三图 PhotosPicker → `/assets` → Event → Timeline → Diary，最后确认可编辑日记与 `mock-day21-ui` 模型标识。后端访问日志确认上述 API 请求均返回 200/201。

首次 Candidate 运行依次暴露三项可复现的 UI 自动化问题：宿主 SwiftUI Cell 被误选、系统 PhotosPicker 的 `PXGGridLayout-Info` Image 存在但被 XCTest 标记为不可点击、以及结果区因 `List` 惰性渲染未出现在可访问性树。测试现以语义 identifier 定位网格项，并用该项实时 frame 的中心点执行点击；日记结果先验证 Event 后滚动到可编辑区。另将问答提交动作显式取消 `TextField` 焦点，避免多行输入键盘遮挡底部 Tab。三项修复均由上述实际 Candidate 运行验证。

`MemoLensLiveIntegration` Scheme：23 passed / 0 skipped / 0 failed。三条 Live 测试实际访问隔离 FastAPI：

- Day 16：2 图上传、单/多图 QA 和 citation。
- Day 17：8 图 Asset → Event → Timeline → Diary → PATCH，含 EXIF 时间和引用。
- Day 18：Provider/usage、Event 浏览、索引重建、搜索和来源 Asset 元数据。

后端访问日志确认相关 HTTP 请求均真实发生，没有把 skipped test 或单纯 `xcodebuild` 退出 0 当作通过。

## 内部候选录屏

旧的空状态导航录屏仅证明入口稳定，不替代 PhotosPicker 主流程。新的主流程候选使用同一隔离 Simulator 和公开合成素材录制，且与通过的 Candidate UI test 同步运行：

- 路径：`/tmp/MemoLens-Day21-photospicker-20260716.mp4`
- 大小：33,809,905 bytes
- SHA-256：`b354078a81d2a6a6feca7d36e0d9bef9798e33c3a7d7c29c94ce0ac5c6a98833`
- 录制期间测试：1 passed / 0 failed

根据仓库的高 Token 文件约束，本轮只读取文件大小和 SHA-256；系统 Spotlight 未返回时长/分辨率，因此不编造该元数据，也没有用模型观看、分析或总结任何视频帧。该文件是内部候选，不进入 Git。

该录屏与 Candidate test 一起证明公开合成素材上的 PhotosPicker → QA/Diary 跨进程 UI 主流程；它仍只验证本地 Mock Provider 的传输、状态机和引用闭环，不代表真实视觉语义质量。

## P0/P1 与 Git 候选边界

当前日志没有活动 P0。现有 P1 均保留，未以候选版本强行关闭：逐条删除、真实模型 grounding、长调用反馈、训练型 embedding、HEIC 等不阻塞受控的本地 Mock 演示，并已在 README/录制脚本中明确降级边界。

审计发现 `pictures/` 和真实 Provider raw retry artifact 原本会被首次 `git add -A` 纳入。现已修复 `.gitignore`，并新增源码候选审计：检查私有路径是否 ignored、二进制 allowlist、5 MiB 上限、Key/Bearer/private key 和个人绝对路径。加入 Candidate Scheme 后的最终候选为 161 个文件、1,818,109 bytes、9 个已分类二进制；无超过 5 MiB 文件、无疑似凭据、无个人绝对路径。`ISSUE-20260715-012` 已解决。

仓库仍无 Git HEAD，因此不会伪造 revision，也没有创建 commit/tag。`docs/releases/v0.1.0-mvp-checklist.md` 的功能、评测、隐私和 iOS 门禁均已通过；Git/标签组仍保持未勾选，等待用户确认首次公开/脱敏文件清单。

## 验收结论

- iPhone Simulator 稳定展示问答、日记、记忆和设置入口，两个主流程的真实本地 API 状态机由 Live Integration 通过。
- README/Docker Mock 路径、缓存、usage 和稳定错误路径从空卷复现。
- 25 条最小评测可重跑，Mock 与真实 Provider 指标边界未混算。
- 候选源码已通过隐私/大小/secret 审计；P0 为 0，没有影响受控演示且无规避方式的 P1。
- 当前可标记为“内部 MVP candidate”；Day 21 的功能门禁已完成，剩余发布门禁仅为首次 Git baseline 与 tag。
- `v0.1.0-mvp` Git tag 尚未创建，首次 Git baseline 仍需用户确认。
