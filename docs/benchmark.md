# MemoLens Benchmark

> 生成于 Day 26。所有数字都按评测范围保存；禁止把 Mock、公开合成外部调用和历史脱敏人工质量合并为单一分数。

## 可比性边界

| 范围 | Provider / Model | 输入 | 能说明什么 | 不能说明什么 |
| --- | --- | --- | --- | --- |
| Mock 合同观察 | mock / mock-eval-v1 | 50 条公开合成 `core_v2` | schema、引用、拒答、缓存与稳定快照 | 真实视觉/OCR/grounding、线上性能 |
| 外部调用合同 | minicpm_v / MiniCPM-o-4.5 | 3 个公开合成冷调用 + 1 个缓存复用 | 外部调用、引用合同、缓存、token、延迟 | 真实语义质量或跨模型优劣 |
| 脱敏人工质量 | minicpm_v / MiniCPM-o-4.5 | 历史 25-case v7 人工审核聚合 | grounding、claim support、citation 正确性 | 当前外部网络延迟、token 或成本 |

当前只配置一个外部模型，因此没有跨模型排名。
Prompt 版本：Mock 使用 `visual_qa_v4` / `event_extraction_v7`；公开外部调用使用 `visual_qa_v4`；脱敏人工质量使用 v7 记录的 Prompt 合同。

## 指标

- Mock：50/50 合同通过；schema/citation/refusal 均为 100%；Day 25 的 5 轮稳定快照为 `85691d5838c57b3ce6acd1a6dd3eaf171befb1b8d67f0218bf8f4e1cda4a5394`。
- 外部 Provider：3 个冷调用；P50/P95 为 1923.294/2051.523 ms；输入/输出 token 为 1755/325；缓存命中 1 次。单价配置为 0，不能表述为免费。
- 脱敏人工质量：case fully-supported 84.00%；claim fully-supported 91.84%；citation correctness 100.00%。历史真实批次 P50/P95 为 2237.342/23989.519 ms，仅用于历史失败归因。

不生成将三类范围放在同一坐标轴的性能图：那会误导为可直接比较的部署或模型排名。

## 代表性失败案例

| Case | 当前状态 | 根因 | 当前防线 |
| --- | --- | --- | --- |
| `VQA-PARTIAL-SPECIFICITY` | open_partial_support | Visual QA 的自然语言答案没有逐 claim 绑定类别置信度或证据 span。 | 保留 visible evidence 边界，将 partial support 与 fully supported 分开统计。 |
| `EVT-001-SEQUENCE-UNDERRECALL` | open_partial_support | 严格 sequence edge 需要同一对象可验证的前后状态，当前感知输出没有给出足够证据。 | 不降低 sequence 证据门槛；保留 uncertainty，未来增加 fact-to-source 对齐或独立状态转换抽取。 |
| `EVT-004-CITRUS-MERGE` | fixed_regression_retained | 旧抽取合同没有要求全输入覆盖或可审计的跨图 grouping 依据。 | event_extraction_v6/v7 增加 source coverage、主题聚合拆分和不确定 activity 降级；定向复测已变为四个单来源 Event。 |
| `OCR-002-REPAIR-LEAK` | fixed_regression_retained | 修复回合只校验 schema 与引用，没有检测 answer 是否复述内部指令。 | 增加 repair-leak 检测与版本化 Prompt/cache；计划是否已发生仍需按证据边界回答。 |
| `ANS-003-REFUSAL-STATE` | fixed_regression_retained | 拒答文本、insufficient_evidence 和 citations 没有被作为同一一致性合同校验。 | memory_answer_v2 令拒答状态与空 citations/low confidence 一致，并对程序性顺序问题增加动作证据门槛。 |

## 复现

```bash
.venv/bin/python eval/build_day26_benchmark.py
```
运行器只读取公开合成结果和脱敏聚合，不读取 `pictures/`、私有 review、模型回答、Provider URL 或凭据。

结果状态：`complete_scope_separated_benchmark`；失败案例：5 条。
