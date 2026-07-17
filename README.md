# MemoLens（拾光）

面向 iOS 的多模态个人记忆助手。`v0.1.0` 的核心承诺不是“图片直接写日记”，而是可回溯的证据链：

```mermaid
flowchart LR
  A["Asset\n素材身份与哈希"] --> E["Event\n事实与不确定性"]
  E --> T["Timeline\n确定性排序"]
  T --> D["Diary\n段落级引用"]
  E --> I["Memory Index\n可重建派生层"]
  D --> I
  I --> G["Grounded Answer\n检索证据与引用"]
```

Asset 提供可追溯素材身份；Event 分离可见事实与不确定推测；Diary 的每个段落保留 Event/Asset 引用；Memory Answer 只基于检索到的 Event 回答并返回引用。

## 3 分钟公开合成 Mock 验证

这是一条进程内测试路径，不启动产品服务、不需要 API Key、GPU、Docker 或外部网络，也不执行真实视觉理解。

```bash
python -m venv .venv
.venv/bin/python -m pip install -e "./backend[dev]"
.venv/bin/ruff format --check backend eval scripts
.venv/bin/ruff check backend eval scripts
.venv/bin/pytest -q backend
.venv/bin/python scripts/check_repository_consistency.py
.venv/bin/python eval/run_core_eval.py \
  --fixtures eval/fixtures/core_v2.jsonl \
  --output /tmp/core_v2_mock.jsonl
.venv/bin/python eval/verify_core_v2_reproducibility.py
```

成功标准是 `core_v2` 的 50 条公开合成合同全部通过，并得到稳定快照；它证明 schema、引用、拒答、缓存和回归边界，不能证明真实视觉质量、外部 Provider 性能或线上容量。

## v0.1.0 benchmark 摘要

| 范围 | 当前证据 | 不能推出 |
| --- | --- | --- |
| Mock 合同 | 50/50 公开合成 `core_v2` 通过；schema/citation/refusal 均为 100% | 真实视觉/OCR/grounding 质量或部署性能 |
| 外部调用合同 | 单模型 `MiniCPM-o-4.5` 公开卡片 3 次冷调用；P50/P95 `1923.294/2051.523 ms` | 跨模型排名、真实语义质量或价格结论 |
| 脱敏人工质量 | 历史 v7：case fully-supported 84%，claim fully-supported 91.84%，citation 100% | 当前网络延迟、token 或成本 |

完整范围、来源哈希与失败案例见 [`docs/benchmark.md`](docs/benchmark.md)。

## 演示与发布边界

- [`.github/SANITIZED_SNAPSHOT.md`](.github/SANITIZED_SNAPSHOT.md)：公开仓库从净化快照开始，不包含本地私有历史和指向该历史的 tags。
- [`docs/demo/recording-script.md`](docs/demo/recording-script.md)：只用公开合成素材的 4–6 分钟口播与录制清单。
- [`docs/releases/v0.1.0.md`](docs/releases/v0.1.0.md)：最终 iOS UI 验收、已实现能力、P1 限制与本地发布证据。
- 仓库不嵌入视频/GIF，避免把未经审计的录屏二进制纳入发布物；最终演示以公开合成 Simulator 的 `.xcresult` 为可复跑证据，而不是以剪辑画面替代测试结果。

## 文档入口

- [`docs/development/codebase-guide.md`](docs/development/codebase-guide.md)：目录职责、后端/iOS 模块、17 条 API、设置、脚本和维护不变量。
- [`docs/architecture/system-architecture.md`](docs/architecture/system-architecture.md)：系统组件、数据流、Model Gateway 和失败边界。
- [`docs/privacy-and-data.md`](docs/privacy-and-data.md)：API Key、图片落盘、元数据、网络、日志和删除限制。
- [`CONTRIBUTING.md`](CONTRIBUTING.md)：只使用公开合成素材与 Mock 的贡献、测试和范围约束。
- [`SECURITY.md`](SECURITY.md)：凭据、私有媒体和漏洞报告的安全边界。
- [`docs/benchmark.md`](docs/benchmark.md)：按 Mock、外部调用和脱敏人工质量拆分的 benchmark。
- [`demo_assets/README.md`](demo_assets/README.md)：公开合成演示素材的来源与审计方式。
- [`docs/demo/recording-script.md`](docs/demo/recording-script.md)：最终录制脚本和“已实现/仅 Mock/未实现”口径。
- [`backend/README.md`](backend/README.md)：本地后端开发与 API 示例。
- [`ios/README.md`](ios/README.md)：iOS 工程与模拟器测试。
- [`eval/README.md`](eval/README.md)：评测合同、隐私隔离和复现方式。
- [`docs/releases/v0.1.0-mvp-checklist.md`](docs/releases/v0.1.0-mvp-checklist.md)：Day 21 候选门禁和首次 Git/tag 边界。
- [`docs/README.md`](docs/README.md)：完整文档导航。

GitHub CI 只运行公开合成 `core_v2` 的进程内 Mock 合同、Ruff、pytest 和源码边界审计；它不启动 Docker、不调用外部 Provider，也不读取私人图片。详见 [`.github/workflows/mock-ci.yml`](.github/workflows/mock-ci.yml)。

完整路线见 [`项目规划.md`](项目规划.md)。Day 1～28 验收证据位于 [`docs/reports/`](docs/reports/)。
