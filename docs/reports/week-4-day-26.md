# Week 4 Day 26：范围分离的 Benchmark 与失败案例

日期：2026-07-16  
状态：完成

## 交付物

- [Benchmark 文档](../benchmark.md)
- [可审计 JSONL](../../eval/results/day26_benchmark.jsonl)
- [构建器](../../eval/build_day26_benchmark.py)

构建器从四份公开/脱敏产物读取数据，并将各来源 SHA-256 与输入 Git revision 写入结果；它拒绝缺失、失败或不完整的输入，不读取 `pictures/`、私有 review、Provider URL、凭据或模型回答。

## 当前结论

| 范围 | 结论 | 不可推导的结论 |
| --- | --- | --- |
| 50-case `core_v2` Mock | schema、引用、拒答合同均为 100%；5 轮快照一致 | 真实视觉、OCR、grounding 或线上性能 |
| Day 24 外部 Provider | `MiniCPM-o-4.5` 的公开卡片调用合同通过；冷调用 P50/P95 为 `1923.294/2051.523 ms` | 真实语义质量、跨模型优劣或免费成本 |
| Day 14 v7 脱敏人工质量 | case fully-supported `84%`、claim fully-supported `91.84%`、citation `100%` | 当前网络延迟、token、成本或容量 |

当前只有一个获配置的外部模型，因此 benchmark 不产生跨模型排名。为避免把不同测试环境伪装为横向性能比较，文档没有生成单一柱状图；范围矩阵和分组指标是唯一可审计的呈现方式。

## 失败案例

报告列出 5 个代表性案例：两个仍在跟踪的质量边界（VQA 过度具体、Event 顺序召回不足），以及三个已修复但保留回归的历史案例（柑橘误合并、repair 指令泄漏、拒答状态不一致）。每项均包含根因、防线、状态和来源路径。

## 验证

```bash
.venv/bin/ruff check eval/build_day26_benchmark.py backend/tests/test_day26_benchmark.py
.venv/bin/pytest -q backend/tests/test_day26_benchmark.py
.venv/bin/python eval/build_day26_benchmark.py --check-contract
```

结果：Ruff 通过；2 项 Day 26 构建器单测通过；输入范围数为 3、失败案例数为 5、scope separation 已验证。
