# Week 4 Day 25：冻结 Mock 回归观察与可复现性复核

日期：2026-07-16  
状态：完成  
范围：公开合成 `core_v2` 的进程内 Mock 回归观察；不调用外部 Provider，不部署模型或服务，不做吞吐、容量或线上延迟结论。

## 方法

运行器 [`eval/run_day25_mock_observation.py`](../../eval/run_day25_mock_observation.py) 对冻结的 50 条 `core_v2` 运行五次。每次调用 `evaluate()` 都为每个 fixture 建立独立临时 SQLite/TestClient 环境，结束后自动清理；网络保持禁用。

稳定性比较沿用 Day 23：忽略宿主机调度会改变的端到端 `latency_ms` 与 `average_latency_ms`，保留 fixture、状态、断言、错误分类、缓存/usage 计数及汇总合同。运行器还把每轮 wall-clock 与 case 合同耗时单独写入结果，明确标记为 host-dependent observation。

```bash
.venv/bin/python eval/run_day25_mock_observation.py
```

## 结果

- fixture/freeze SHA-256 与 Day 22–23 冻结版本一致，Git 输入为 `44946dd`。
- 五轮均为 `50/50` 自动合同通过，六类错误分类均无失败。
- 五轮稳定快照全部一致：

```text
85691d5838c57b3ce6acd1a6dd3eaf171befb1b8d67f0218bf8f4e1cda4a5394
```

- 每轮均有 `59` 条 Mock 调用记录、`3` 次缓存命中，`input_tokens/output_tokens/estimated_cost_usd` 均为 0。
- 五轮整批 wall-clock P50/P95：`1883.397 / 1945.657 ms`。
- 每轮 case 合同 P50 的中位数：`27.353 ms`；各轮 case 合同 P95 的最大值：`57.169 ms`。

完整安全元数据见 [day25_core_v2_mock_observation.jsonl](../../eval/results/day25_core_v2_mock_observation.jsonl)。文件不含图片、提示词、模型回答、Provider URL 或凭据。

## 解释边界

该结果只证明：冻结公开合同在五次隔离 Mock 运行中没有漂移，缓存合同稳定，且本机进程内回归耗时处于本次观察范围。它不证明真实模型质量、OCR/grounding、外部 Provider 延迟、模型 serving 性能、并发吞吐或系统容量。

真实外部调用的单图/多图延迟、token 与缓存证据单独见 Day 24；两类结果不可混算。若 Day 26 对外展示 benchmark，必须继续分别标示 `Mock contract observation` 与 `external Provider baseline`。

## 验证

```bash
.venv/bin/ruff check eval/run_day25_mock_observation.py backend/tests/test_day25_mock_observation.py
.venv/bin/pytest -q backend/tests/test_day25_mock_observation.py
```

结果：Ruff 通过；2 项 Day 25 运行器单测通过。Starlette `TestClient` 的既有弃用警告不影响结论。
