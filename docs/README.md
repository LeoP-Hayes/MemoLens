# MemoLens 文档导航

`docs/` 按文档功能分类。新增文档应放入对应目录，并在本页补充入口；根目录只保留本导航。

## 开发维护

- [`development/codebase-guide.md`](development/codebase-guide.md)：目录职责、核心数据流、后端/iOS 模块、完整 API、设置、脚本和维护不变量。

## 架构设计

- [`architecture/system-architecture.md`](architecture/system-architecture.md)：Asset → Event → Diary → Memory 主链路、运行组件、数据流、Model Gateway 与失败边界。
- [`architecture/domain-models.md`](architecture/domain-models.md)：Asset、Event、Diary、GenerationJob 的领域模型、关系和存储约束。

## 隐私与演示

- [`privacy-and-data.md`](privacy-and-data.md)：API Key、图片与元数据落盘、网络日志和当前数据删除限制。
- [`../CONTRIBUTING.md`](../CONTRIBUTING.md)：公开合成素材、Mock 测试、贡献流程和禁止的部署范围。
- [`../SECURITY.md`](../SECURITY.md)：敏感信息和漏洞披露边界。
- [`demo/recording-script.md`](demo/recording-script.md)：公开合成素材下的最终演示分镜、能力口径和清理步骤。
- [`../demo_assets/README.md`](../demo_assets/README.md)：可重建公开演示素材的来源与审计合同。

## 功能与实现

- [`features/event-extraction.md`](features/event-extraction.md)：多图 Event 抽取 API、当前 v7 合同、历史 v5 fallback 与真实 Provider 验收。
- [`features/event-timeline.md`](features/event-timeline.md)：Event 时间排序、可解释去重、证据合并规则与边界验收。
- [`features/diary-generation.md`](features/diary-generation.md)：四种 Diary 风格、引用映射、重写、编辑与冲突处理。
- [`features/memory-search.md`](features/memory-search.md)：Event 检索文档、FTS5、向量后端、RRF、过滤和索引一致性。
- [`features/memory-answer.md`](features/memory-answer.md)：历史问题过滤、grounded answer、Event/Asset/Diary 引用、拒答和审计。

## 项目进度

- [`reports/codebase-maintenance-2026-07-16.md`](reports/codebase-maintenance-2026-07-16.md)：post-release 全仓结构整理、鲁棒性修复和最终回归证据。
- [`reports/week-1-report.md`](reports/week-1-report.md)：第一周后端与视觉问答闭环里程碑。
- [`reports/week-2-report.md`](reports/week-2-report.md)：第二周领域建模、Event 抽取及后续计划。
- [`reports/week-2-exit.md`](reports/week-2-exit.md)：第二周七项出口标准、复现命令和第三周入口门禁。
- [`reports/week-3-day-15.md`](reports/week-3-day-15.md)：SwiftUI 工程、DTO、网络层、Mock UI 与模拟器验收。
- [`reports/week-3-day-16.md`](reports/week-3-day-16.md)：PhotosPicker、多图上传、视觉问答、重试与 live API 集成验收。
- [`reports/week-3-day-17.md`](reports/week-3-day-17.md)：8 图 Event/Timeline/Diary、EXIF 时间线、段落引用和编辑保存验收。
- [`reports/week-3-day-18.md`](reports/week-3-day-18.md)：设置持久化、Provider 检测、记忆搜索和 Asset 来源跳转验收。
- [`reports/week-3-day-19.md`](reports/week-3-day-19.md)：25 条最小评测、运行指纹、质量/延迟/usage 指标和失败模式验收。
- [`reports/week-3-day-20.md`](reports/week-3-day-20.md)：Mock Quick Start、架构/隐私文档、公开合成素材和录制门禁验收。
- [`reports/week-3-day-21.md`](reports/week-3-day-21.md)：后端/Docker/iOS 候选回归、缓存/错误路径、内部录屏与首个 Git baseline 边界。
- [`reports/week-4-day-22.md`](reports/week-4-day-22.md)：50 条公开合成 `core_v2` fixture、错误分类和冻结合同。
- [`reports/week-4-day-23.md`](reports/week-4-day-23.md)：独立运行复现、稳定快照和宿主机噪声归一化。
- [`reports/week-4-day-24.md`](reports/week-4-day-24.md)：公开合成素材上的外部 Provider 合同基线与网络边界。
- [`reports/week-4-day-25.md`](reports/week-4-day-25.md)：50 条冻结 `core_v2` 的五轮进程内 Mock 观察。
- [`reports/week-4-day-26.md`](reports/week-4-day-26.md)：范围分离 benchmark、成本边界和失败案例。
- [`reports/week-4-day-27.md`](reports/week-4-day-27.md)：Mock CI、开源治理、隐私审计和上游贡献准备。
- [`reports/week-4-day-28.md`](reports/week-4-day-28.md)：最终公开合成 iOS 验收、发布门禁和本地 tag 边界。
- [`reports/pre-week3-audit-2026-07-15.md`](reports/pre-week3-audit-2026-07-15.md)：Day 1～15 全仓审计、修复项、回归证据与剩余边界。
- [`../ios/README.md`](../ios/README.md)：iOS 工程入口、常规/Live Xcode 测试命令和 Day 17 代码结构。
- [`../eval/README.md`](../eval/README.md)：Day 14 的 JSONL fixture 合同、隐私规则、运行方式与指标边界。

## 质量与问题

- [`quality/project-issue-log.md`](quality/project-issue-log.md)：已经真实发生、完成分析或得到缓解的问题。
- [`quality/open-questions.md`](quality/open-questions.md)：尚未解决的问题、候选优化和新功能。

## 发布门禁

- [`releases/v0.1.0-mvp-checklist.md`](releases/v0.1.0-mvp-checklist.md)：候选功能、iOS、评测、隐私和 Git/tag 检查清单。
- [`releases/v0.1.0.md`](releases/v0.1.0.md)：v0.1.0 已实现能力、P1 限制、规避方式和发布边界。
- [`governance/upstream-pr-proposal.md`](governance/upstream-pr-proposal.md)：仅本地准备、尚未提交的上游小型贡献提案。

## 面试与复习

- [`interview/interview-highlights-asset-event-diary.md`](interview/interview-highlights-asset-event-diary.md)：Asset → Event → Diary 核心架构亮点与面试表达。
- [`interview/interview-daily-2026-07-12.md`](interview/interview-daily-2026-07-12.md)：2026-07-12 每日面试复习题快照。
- [`interview/interview-daily-2026-07-14.md`](interview/interview-daily-2026-07-14.md)：2026-07-14 Event fallback、SQLite 与工程边界复习。
- [`interview/interview-daily-2026-07-16.md`](interview/interview-daily-2026-07-16.md)：2026-07-16 当前发布状态、iOS 和可复现门禁复习。
- [`interview/interview-daily-2026-07-17.md`](interview/interview-daily-2026-07-17.md)：2026-07-17 领域模型、评测范围与发布边界复习。
- [`interview/interview-review-history.md`](interview/interview-review-history.md)：历次复习主题和角度索引。

## 归档规则

- 架构决策、领域模型和数据关系放入 `architecture/`。
- 单项功能的 API、实现策略和验收证据放入 `features/`。
- 周报、阶段总结和里程碑报告放入 `reports/`。
- 已发生问题写入 `quality/project-issue-log.md`；未解决问题写入 `quality/open-questions.md`。
- 面试材料和按日期生成的复习内容放入 `interview/`。
- 图片、图表等文档资源放入所属文档分类下的 `assets/`，例如 `reports/assets/`，不要散落在根目录。
