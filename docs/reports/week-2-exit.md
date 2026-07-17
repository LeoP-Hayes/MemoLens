# 第二周出口验收

> 验收日期：2026-07-15
> 结论：第二周功能与评测出口通过；第三周 Xcode/Simulator 入口已于 2026-07-15 通过。

## 出口证据

| 出口标准 | 结果 | 可重复证据 |
| --- | --- | --- |
| 8 张照片可生成有序事件和日记 | 通过 | `test_eight_timestamped_photos_generate_total_event_order_and_cited_diary` 以逆序上传 8 张带唯一 EXIF 时间的图片，得到 7 条 `captured_at` 顺序边；Timeline 保留顺序，Diary 段落引用全部 8 张素材 |
| 可见事实和推测在数据层分离 | 通过 | `EventCreate.visible_facts` / `uncertain_claims` schema 与重叠拒绝测试 |
| 每个日记段落可回溯到素材 | 通过 | `DiaryParagraph.event_ids/source_ids` 持久化与生成、编辑、重写回归 |
| 风格重写不重复视觉抽取 | 通过 | Spy Provider 回归确认 rewrite 只调用 Diary writer |
| 历史问题定位正确事件和素材 | 通过 | Memory Search / Answer 的 Event、Asset、Diary、Paragraph 引用测试与真实 Day 14 审核 |
| 无证据问题拒答 | 通过 | 代码门控、模型结构化拒答、25 条 core fixture 的拒答指标 |
| 20～30 条核心 fixture 可重复评测 | 通过 | `core_v1` 固定 25 条；22 条 Mock 自动项重跑全通过，3 条人工项已有独立真实 Provider v7 完整审核 |

排序能力的边界保持不变：只有 Event 已有可靠视觉状态边，或事件内每张素材都有唯一 `captured_at`，才允许生成完整顺序。缺失或冲突的时间不会使用请求位置、文件名或常见流程补序。

## 本次复现结果

```bash
.venv/bin/pytest -q backend
.venv/bin/ruff check backend eval
.venv/bin/python eval/run_core_eval.py --output eval/results/core_v1_mock.jsonl
```

- pytest：157 项通过。
- Ruff：通过。
- Mock core_v1：25 条 fixture；22 条自动项通过、0 失败、3 条人工审核入口；schema、citation、refusal 固定合同均为 `1.0`。
- 当前真实 Provider v7 审核：25/25 最终合同通过，21 supported / 4 partially supported / 0 unsupported；49 条 claim 中 45 supported / 4 partial / 0 unsupported；25/25 citation 正确。

Mock 自动指标与真实人工指标保持为两份独立基线，不跨 Provider 混算。

## 第三周入口门禁

已通过：后端 API、8 图链路、DTO 所需 schema、Mock 无 Key 路径、25 条评测合同和隐私隔离。

已通过：Xcode 26.6、Swift 6.3.3、iOS 26.5 Simulator 和 iPhone 17 Pro 设备可用。复核命令：

```bash
.venv/bin/python scripts/check_week3_prereqs.py
```

脚本返回 `ready_for_week3: true`；Day 15 已完成，证据见 `docs/reports/week-3-day-15.md`。Docker VM 出站问题不阻塞当前本地 Mock 开发，但必须在 Day 21 Docker 回归前关闭。
