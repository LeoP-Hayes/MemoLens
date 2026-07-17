# Week 4 Day 28：最终回归与 v0.1.0 本地发布

> 日期：2026-07-16
> 范围：最终公开合成回归、iOS UI 验收、README/release notes、P0/P1 复核、文档链接和本地 Git tag。
> 非范围：私人媒体读取、真实 Provider 调用、本地模型或部署、远端推送、GitHub Release、外部视频托管。

## 最终 iOS 验收

首次复跑暴露了一个环境问题：旧 Candidate Simulator 的遗留媒体使 PhotosPicker 三次选择在后端 SHA-256 去重后只得到 2 个唯一 Asset，因而无法满足 Diary 的最少 3 个素材合同。没有擦除旧设备，而是新建 `MemoLens-Day28-Public` Simulator，并且只导入 `demo_assets/public/01-arrival.jpg`、`02-notes.jpg`、`03-coffee.jpg`。

临时回环 Mock 后端使用 `provider=mock`、`model=mock-day21-ui`；不配置 Key，不调用外部网络。`MemoLensCandidateDemo` 的 `testDay21SyntheticPhotosPickerQuestionAndDiaryCandidate` 最终为：

```text
device: MemoLens-Day28-Public (iPhone 17 Pro, iOS 26.5)
PhotosPicker → QA → Event → Timeline → Diary
passed: 1 / failed: 0 / skipped: 0
```

以 `.xcresult` 的测试状态作为证据；没有读取截图或视频帧。旧设备失败被记录为 `ISSUE-20260716-020`，并通过隔离的公开素材设备消除。

## 发布门禁

- 后端 Ruff、pytest、`core_v2` 公开合成合同、稳定快照、Day 26 benchmark 输入、Day 20 公开素材、Day 27 治理和候选源码审计全部重跑。
- 隔离 HTTP Mock 候选验证完成两轮完整流程：3 个 Asset 去重、1 次 cache hit、8 条 usage、0 token，以及 4 个稳定错误合同均通过。
- README 第一屏新增架构图、无部署的公开合成 Mock 验证和 benchmark 摘要；本仓库不嵌入未经审计的录屏二进制。
- `docs/releases/v0.1.0.md` 列出已实现能力、没有未关闭 P0 的结论，以及所有未关闭 P1 的影响与规避方式。
- `scripts/check_day28_release.py` 校验发布文档、本地链接、P0 状态和 `v0.1.0` tag 指向当前提交。

## 发布边界

本日创建的是本地 annotated Git tag `v0.1.0`。当前仓库没有配置 Git remote，故不声称已经推送、创建 GitHub Release、托管演示视频或部署服务。对外发布需要所有者另行选择远端和发布渠道。
