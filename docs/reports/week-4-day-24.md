# Week 4 Day 24：外部 Provider 调用基线

日期：2026-07-16  
状态：完成  
范围：只验证外部 Provider 的公开合成调用合同、缓存与观测边界；不部署本地模型、不启动模型服务、不读取或上传私有素材。

## 输入与执行边界

- 运行器：`eval/run_day24_external_provider.py`。
- 输入：脚本在内存中生成的 3 组 JPEG，均有 `MemoLens public synthetic fixture` 与 `NO PRIVATE DATA` 标记；不会读取 `pictures/`、私有 review 或用户上传文件。
- 隔离：每次运行使用临时 SQLite 和进程内 TestClient，运行结束自动清理；没有启动本地 HTTP 服务或模型 endpoint。
- Provider：已配置的外部 `minicpm_v / MiniCPM-o-4.5`。结果不写入 Base URL、凭据、提示词、图片字节或模型回答。

## 执行结果

实际成功运行：

```bash
.venv/bin/python eval/run_day24_external_provider.py --execute \
  --output eval/results/day24_external_provider_external_network.jsonl
```

| 探针 | 结果 | Provider 延迟 | 端点耗时 | 说明 |
| --- | --- | ---: | ---: | --- |
| 健康检查 | 通过 | — | — | 外部模型目录包含当前配置模型 |
| 单图 320×180 | 通过 | 1923.294 ms | 1932.070 ms | 引用合同通过 |
| 单图 640×360 | 通过 | 1741.587 ms | 1749.748 ms | 引用合同通过 |
| 同请求缓存复用 | 通过 | 0 ms | 5.750 ms | `cached=true` |
| 双图 640×360 | 通过 | 2051.523 ms | 2060.214 ms | 输入集合内引用合同通过 |

- 冷调用 P50/P95：`1923.294 / 2051.523 ms`。
- `model_calls`：4 条记录，其中 1 次缓存命中；累计 `1755` 输入 token、`325` 输出 token。
- 估算成本：`0 USD`，原因是当前配置的输入/输出单价均为 `0`；不得据此表述真实 Provider 调用免费。
- 结果文件：[day24_external_provider_external_network.jsonl](../../eval/results/day24_external_provider_external_network.jsonl)。

## 失败归因与边界

首次在受限执行网络中运行时，Provider 健康检查返回 `provider_unavailable`，并且没有上传任何卡片、没有模型调用或 token 消耗。在同一 Provider、同一公开合成输入下，于允许外部网络的环境复测后成功。该现象记录为执行环境路由差异，不切换 Provider，也不以本地模型替代。

这不是语义质量评测：卡片用于验证图片上传、结构化响应、引用、缓存、延迟、token 与错误边界。真实视觉感知、OCR、grounding 和 claim 质量仍保持在既有人工评审与 `OPEN-004/005/008` 的范围内。

## 验证

```bash
.venv/bin/ruff check eval/run_day24_external_provider.py backend/tests/test_day24_external_provider.py
.venv/bin/pytest -q backend/tests/test_day24_external_provider.py
```

结果：Ruff 通过；4 项 Day 24 运行器单测通过。Starlette `TestClient` 的既有弃用警告不影响本次结论。
