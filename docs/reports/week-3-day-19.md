# 第三周 Day 19 验收

> 日期：2026-07-15
> 状态：完成

## 运行合同

Day 19 使用 `eval/run_day19_eval.py` 运行固定的 25 条 `core_v1` fixture。当前运行不读取 `.env`、不访问网络，只动态生成纯色 JPEG，并合并已经公开脱敏的 Day 14 v7 人工审核汇总。

复现命令：

```bash
.venv/bin/python eval/run_day19_eval.py \
  --output eval/results/day19_core_v1.jsonl
```

JSONL 首行固定记录：

- fixture SHA-256：`a5c4c796b5914e53b769000df319529ac9c9fd8c4213ce76fc3d893cc6e5788a`。
- 44 个评测相关源码文件的组合 SHA-256：`ee08c9fb3042786324a7d641f09dab2c48c0d89e5a2650171e82eb34ebb095b5`。
- Mock Provider 与模型：`mock / mock-eval-v1`。
- Prompt：`visual_qa_v4 / event_extraction_v7 / diary_*_v2 / memory_answer_v2`。
- Mock 是确定性实现，不执行随机采样，因此 `temperature/top_p/seed=null`，并明确标记 `not_applicable_deterministic_mock`。

当前仓库的 `main` 没有任何 Git history，所有项目文件仍是 untracked，因此不存在可记录的 HEAD commit。运行合同如实写入 `git_commit=null`、`git_state=no_history_source_fingerprint_used`，使用精确源码指纹替代，不伪造提交哈希。首个安全 Git 基线由 `OPEN-011` 跟踪。

## 当前确定性评测结果

| 指标 | 结果 | 适用边界 |
| --- | ---: | --- |
| Fixture | 25 | 22 自动 + 3 人工入口 |
| 自动项 | 22 passed / 0 failed | 隔离 SQLite + Mock |
| Schema 通过率 | 1.0000 | 自动合同 |
| Citation correctness | 1.0000 | 输入/领域引用关系，不等同语义支持 |
| Refusal correctness | 1.0000 | 固定无效数量、重复来源、空检索与冲突日期 |
| Mock P50 | 6.195 ms | 本机流程基线 |
| Mock P95 | 18.204 ms | 本机流程基线 |
| 模型调用 | 15 | 每 case 独立数据库后汇总 |
| 缓存命中 | 1 / 15，0.0667 | `QA-001` 同请求重复探针 |
| 输入/输出 token | 0 / 0 | Mock 不产生真实 token |
| 估算成本 | USD 0 | 仅 Mock，不是第三方成本 |

第二次使用同一命令写入 `/tmp` 的独立重跑具有相同 source/fixture 指纹、质量指标、15 次调用、1 次缓存命中和零 token；只有 P50/P95 按本机调度正常波动。

## 真实 Provider 质量与延迟边界

本轮没有重新上传或读取私有图片。Day 19 只加载 `manual_review_day14_v7_full.jsonl` 的公开脱敏聚合：

- 25 个 case：21 supported / 4 partially supported / 0 unsupported，fully-supported rate `0.84`。
- 49 条 claim：45 supported / 4 partially supported / 0 unsupported，fully-supported rate `0.9184`。
- 无依据断言率按 `unsupported claim / applicable claim` 定义，为 `0.0`；partial claim rate 单列为 `4/49 = 0.0816`，没有把 partial 隐藏成完全正确。
- 25/25 citation 正确，真实 Provider citation correctness 为 `1.0`。

历史 `real_core_v1_day14_v7_full.jsonl` 主批次的 25 条 case 延迟为 P50 `2237.342 ms`、P95 `23989.519 ms`。这是隔离复测合并前的历史 checkpoint，不是本轮重跑，也没有与 Mock 延迟混算。公开脱敏历史 artifact 不含 token，因此 Day 19 明确记录 real-provider token 为 unavailable；Mock 的零 token 不能作为真实成本证据。

## 失败案例与剩余质量边界

本轮 22 条自动项没有失败，但不能只报告平均分。JSONL 额外保存两类真实 v7 剩余 failure mode：

1. `QUALITY-VQA-OVER-SPECIFIC`：VQA 对内容物、年龄、服装或小包装用途可能给出比可见证据更具体的类别描述。继续由 `OPEN-004` 跟踪，不把 partially supported 算作 fully supported。
2. `QUALITY-EVENT-SEQUENCE-UNDERRECALL`：严格 sequence edge 门槛已经阻止伪 `captured_at` 和常识顺序，但 `EVT-001` 未召回可验证局部状态转换，只能安全保留顺序未知。继续由 `OPEN-005` 跟踪，不降低证据门槛换取表面召回。

## 验收结论

- 25 条最小评测已真实执行并保存为可重跑 JSONL。
- 模型、Prompt、fixture、源码指纹和采样边界已固定；Git commit 因仓库无历史而如实为空。
- Schema、引用、拒答、无依据断言、partial claim、P50/P95、缓存、token 和成本均有明确数值及适用范围。
- 私有图片没有被本轮读取、上传或重新交给模型；真实语义指标来自已完成的公开脱敏人工审核，未冒充 Day 19 新模型运行。
- `day19_core_v1.jsonl` 结构检查为 30 条记录且状态完整；后端 186 项 pytest 全部通过，`ruff check backend eval` 通过。唯一警告是已由 `OPEN-009` 跟踪的 Starlette TestClient/httpx 弃用提示。
