# Week 4 Day 22：公开合成 `core_v2` 评测集

## 目标与范围

在不读取 `pictures/`、私有人工 review、真实 Provider 原始响应或任何用户图片的条件下，将公开可复现的 Mock 合同集从 25 条扩展至 50 条，并冻结版本与错误分类。

## 实现

- 新增 `eval/fixtures/core_v2.jsonl`：50 条全自动、全 `synthetic/generated` fixture。
- 新增 `eval/fixtures/core_v2.freeze.json`：固定 `fixture_count=50`、fixture SHA-256、隐私范围与不可改标签规则。
- `eval/run_core_eval.py` 增加 v2 40～60 条计数合同、全合成范围校验、六类错误类别校验、冻结 SHA-256 校验，以及按错误类别输出失败 fixture ID。
- 多 Event Diary runner 现在实际验证 3～8 个 Event 的段落数与完整 source coverage；不通过真实模型或私有图片构造语义结论。

## 运行与结果

```bash
.venv/bin/python eval/run_core_eval.py \
  --fixtures eval/fixtures/core_v2.jsonl \
  --output eval/results/core_v2_mock.jsonl
```

- 50/50 automated passed，0 failed，0 manual-review placeholder。
- `schema_pass_rate`、`citation_correctness_rate`、`refusal_correctness_rate` 均为 `1.0`。
- 错误类别覆盖：`missed_detection=20`、`misidentification=14`、`unsupported_inference=15`、`incorrect_citation=36`、`temporal_error=6`、`refusal_failure=6`；各类别当前失败 fixture 均为空。

## 不应过度解读

这些指标只说明公开合成输入上的确定性 Mock 流程合同有效，不能代表真实模型的视觉感知、OCR 准确率、事件语义、跨图 grouping 或逐 claim grounding 质量。真实语义质量仍只能引用已脱敏的历史人工聚合；新的真实素材评审需要单独授权，并继续按 `OPEN-004/005/008` 的边界执行。
