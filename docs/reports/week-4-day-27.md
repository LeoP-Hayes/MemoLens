# Week 4 Day 27：Mock CI 与开源治理

> 日期：2026-07-16
> 范围：可公开复现的 CI、贡献治理、候选源码审计与本地上游贡献准备。
> 非范围：本地模型、GPU/CPU/端侧推理、模型容器、产品部署、外部 Provider 调用、私有图片读取、外部 Issue/Fork/PR。

## 交付

- `.github/workflows/mock-ci.yml`：Python 3.11 的 GitHub Actions 工作流，仅执行 Ruff、后端 pytest、公开合成 `core_v2` 进程内 Mock 集成、稳定快照、Day 26 benchmark 输入合同和源码/治理审计。
- `.github/ISSUE_TEMPLATE/` 与 `.github/PULL_REQUEST_TEMPLATE.md`：要求复现信息、隐私脱敏、评测边界和“不新增本地部署”的范围确认。
- `CONTRIBUTING.md`、`SECURITY.md`、`LICENSE`：明确公开合成素材、凭据/私有媒体、MVP 威胁边界和 MIT 许可。
- `scripts/check_day27_governance.py` 与单测：验证所需文件、CI 命令、禁用的 Docker/真实 Provider 路径和关键文字边界。
- `docs/governance/upstream-pr-proposal.md`：本地准备的上游小型贡献提案；没有创建 Issue、Fork、分支或 PR。

## CI 合同

```text
public synthetic core_v2
        │
        ▼
in-process TestClient + Mock Provider
        │
        ├── Ruff / pytest
        ├── core_v2 schema, citation, refusal and cache contract
        ├── deterministic stable snapshot
        ├── scope-separated benchmark input check
        └── source + governance boundary audits
```

工作流不使用 Docker、`MEMOLENS_MODEL_API_KEY`、`run_day24_external_provider.py` 或真实网络模型请求。因此它可以证明公开代码的 Mock 合同和安全边界，不能证明真实视觉质量、外部 Provider 延迟、成本、吞吐或部署容量。

## 本地验收命令

```bash
.venv/bin/ruff check backend eval scripts
.venv/bin/pytest -q backend
.venv/bin/python eval/run_core_eval.py \
  --fixtures eval/fixtures/core_v2.jsonl \
  --output /tmp/day27-core_v2_mock.jsonl
.venv/bin/python eval/verify_core_v2_reproducibility.py
.venv/bin/python eval/build_day26_benchmark.py --check-contract
.venv/bin/python scripts/check_mvp_candidate.py --require-git-head
.venv/bin/python scripts/check_day27_governance.py
```

本地执行结果：Ruff 通过；`205` 项后端 pytest 通过；`core_v2` 为 `50/50` 合同通过、`0` 失败、稳定快照为 `85691d5838c57b3ce6acd1a6dd3eaf171befb1b8d67f0218bf8f4e1cda4a5394`；Day 26 输入合同、候选源码审计和治理审计均通过。候选源码审计扫描 `194` 个候选文件，未发现疑似凭据、个人绝对路径或超过 5 MiB 的文件。GitHub Actions 尚未被推送触发，因此不把本地结果表述为远端 CI 已运行结果。

## 发布前隐私复核

`check_mvp_candidate.py` 复核候选文件、`.gitignore` 私有边界、5 MiB 上限、未分类二进制、典型 Key/Bearer/private-key 模式和个人绝对路径；公开演示素材仍只允许 `demo_assets/public/` 的 manifest-backed 合成卡片。Day 27 的治理脚本进一步约束 CI 不得绕过这一边界。

## 上游贡献结论

目前只有可审查的本地提案，状态为 **未提交**。真正的上游贡献需要所有者对外协作授权，并先核查目标项目的最新贡献约定和现有需求；详见 [`../governance/upstream-pr-proposal.md`](../governance/upstream-pr-proposal.md) 与 `OPEN-015`。
