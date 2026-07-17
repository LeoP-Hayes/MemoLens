# Day 14 核心评测

该目录是第二周至第三周的可重复质量基线，而不是模型能力宣传材料。当前 `core_v1.jsonl` 含 25 条用例：22 条在隔离 SQLite + Mock Provider 下自动运行，3 条为真实 Provider 结果的人工 grounding / claim-to-citation 评审入口。

## Day 19 完整运行

Day 19 将确定性 Mock 合同、公开脱敏 v7 人工质量、历史真实 Provider 延迟、usage/cache/token 和失败模式写入同一份有明确 scope 的 JSONL：

```bash
.venv/bin/python eval/run_day19_eval.py \
  --output eval/results/day19_core_v1.jsonl
```

首行记录 fixture/source SHA-256、Git 状态、模型、Prompt 和采样边界；末行汇总 schema、引用、拒答、无依据断言、partial claim、P50/P95、缓存和 token。该命令不读取私有图片；真实语义质量来自 `manual_review_day14_v7_full.jsonl` 的公开脱敏聚合，并与 Mock 指标分 scope 保存。

## Day 22：`core_v2` 公开合成合同集

`fixtures/core_v2.jsonl` 是冻结的 50 条公开合成用例：15 条多 Event 日记、15 条 OCR/截图入口合同、10 条普通 VQA 入口合同，以及 10 条 grounding/拒答边界。每条均包含场景描述和一个或多个错误类别：`missed_detection`、`misidentification`、`unsupported_inference`、`incorrect_citation`、`temporal_error`、`refusal_failure`。

```bash
.venv/bin/python eval/run_core_eval.py \
  --fixtures eval/fixtures/core_v2.jsonl \
  --output /tmp/core_v2_mock.jsonl
```

`fixtures/core_v2.freeze.json` 固定用例数量与 SHA-256；任何标签、期望结果或类别变更都必须创建新的 fixture 版本，不能修改 v2 来提高分数。该集只使用运行器动态生成的 JPEG 和确定性 Mock，不读取 `pictures/`、私有 review 或真实模型响应。因此其 `schema/citation/refusal` 通过率是公开流程合同证据，不代表真实视觉感知、OCR 准确率或逐 claim grounding 质量；后者继续由 `OPEN-004/005/008` 的授权评审和脱敏聚合单独报告。

v2 输入不再是纯色占位图：运行器按轨道生成 `diary_scene_card`、`ocr_text_card`、`vqa_scene_card` 和 `grounding_boundary_card`。卡片含固定英文标识、序号与 `NO PRIVATE DATA`，为脚本可再生 JPEG；测试只校验格式、尺寸、确定性和空 EXIF，不把卡片内容送给模型分析。

Day 23 使用下列命令在两个独立 SQLite/TestClient 运行间比较归一化合同快照。比较会忽略宿主机相关的端到端延迟和 Provider 调用延迟，但保留 fixture、状态、断言、错误类别、cache/usage 计数和汇总指标。

```bash
.venv/bin/python eval/verify_core_v2_reproducibility.py
```

## Day 24：外部 Provider 公开合成调用基线

`run_day24_external_provider.py` 不读取 `pictures/`、私有 review 或任何用户素材。它在内存中生成带 `NO PRIVATE DATA` 标记的三组 JPEG，并使用临时 SQLite/TestClient 调用已配置的**外部** Provider；`localhost`、Docker bridge 和 Mock Provider 会在预检阶段被拒绝。它不是本地部署、模型服务或压测工具。

默认只做无网络预检：

```bash
.venv/bin/python eval/run_day24_external_provider.py
```

只有在已配置外部 Provider、且所有者明确允许发送公开合成卡片时才执行：

```bash
.venv/bin/python eval/run_day24_external_provider.py --execute \
  --output eval/results/day24_external_provider_external_network.jsonl
```

JSONL 只保存健康检查、HTTP/citation 合同、尺寸、缓存状态、延迟、token、估算成本和稳定错误码；不保存图片、提示词、模型回答、API Key 或 Provider URL。它只证明调用合同、缓存和可观测性，不能证明真实视觉感知、OCR 或逐 claim grounding 质量。

## Day 25：冻结 Mock 回归观察

`run_day25_mock_observation.py` 运行冻结的 `core_v2` 至少两次（默认五次），每轮均使用独立 SQLite/TestClient；网络禁用、只生成公开合成卡片，不读取 `pictures/` 或调用外部 Provider。

```bash
.venv/bin/python eval/run_day25_mock_observation.py \
  --output /tmp/day25_core_v2_mock_observation.jsonl
```

结果文件记录 fixture/freeze/Git 指纹、每轮稳定快照哈希、缓存计数、失败分类、每轮 case 合同耗时与整批 wall-clock 观察。稳定快照会排除宿主机相关的延迟字段；耗时仅用于同一开发环境的回归观察，不能作为本地服务、并发吞吐或线上容量结论。默认拒绝覆盖已有结果，如需新一轮观察请显式传入新的 `--output`。

## Day 26：范围分离的 Benchmark 与失败案例

`build_day26_benchmark.py` 只读取四份安全产物：`core_v2_mock.jsonl`、Day 24 公开合成外部调用、Day 25 Mock 观察和 Day 19 脱敏人工质量聚合。它校验各输入状态与 SHA-256，生成机器可读的 `results/day26_benchmark.jsonl` 和面向阅读的 `docs/benchmark.md`。

```bash
.venv/bin/python eval/build_day26_benchmark.py --check-contract
```

输出严格分开 Mock 合同、公开合成外部调用与历史脱敏人工质量；只有一个外部模型时明确不做跨模型排名。报告的 5 个失败案例同时标明是当前未解决边界还是已修复并保留的回归，不读取私有素材或模型回答。

## 运行

在仓库根目录执行：

```bash
.venv/bin/python eval/run_core_eval.py --output eval/results/core_v1_mock.jsonl
```

结果是 JSONL：首行记录运行合同；每个 `case` 行记录结果；末行汇总 schema、引用和拒答指标。运行使用临时数据库、不读取 `.env`、不调用网络，也不会把图像或模型原文写入结果。

## Fixture 合同与隐私

- 每行都必须有唯一 `id`、`track`、`runner`、`args`、`expected`、`metrics`、`privacy`、`source`。
- `synthetic/generated` 用例只由运行器动态生成确定性场景/OCR/VQA/grounding 卡片，不含真人、真实地理位置、用户原图或 API Key。
- `redacted_reference_only` 仅登记人工审查维度，真实本地素材及响应不得放入 Git 或 JSONL。取得授权并完成脱敏后，才可在受控环境中补充评审结论。
- Mock 的 schema / 引用 / 拒答结果不代表 MiniCPM-V 的感知、grounding 或语义检索质量；这些质量问题由 `GRD-*` 和 `ANS-004` 继续人工标注。

## 当前指标边界

- `schema_pass_rate`：API 响应及运行器明确断言的合同通过率。
- `citation_correctness_rate`：仅评估引用是否来自当前输入或是否完整保留 Event/Asset 关系；不等同于自然语言 claim 已被逐句支持。
- `refusal_correctness_rate`：固定的越界输入、空检索和日期冲突是否按预期拒绝。
- `manual_grounding` / `manual_claim_support`：由私有合并审核文件经过严格校验后聚合；公开结果只能包含计数、分母和比率，不能包含逐条回答、claim、审核备注或素材 ID。

历史 V4.6 快照的 25 个真实 case 已全部完成人工核对和状态归因；其中 8 个合同失败、1 个上游跳过没有可审核语义输出。该边界保留用于失败归因；当前 o-4.5 完整基线见下文。

## 私有人工审核聚合

`aggregate_manual_reviews.py` 只接受 `eval/reviews/private/` 下已经合并、`complete=true` 且所有记录均为 `reviewed` 的 JSONL。它会拒绝多行展开的 JSON 对象、重复 fixture、跨文件重复、非法 verdict、pending 审核和含原始 `response` 的合并记录。

只校验私有合并文件：

```bash
.venv/bin/python eval/aggregate_manual_reviews.py \
  eval/reviews/private/2026-07-14-core-v1-complete-manual-review.jsonl \
  --expected-case-count 25 \
  --check-only
```

生成可公开的脱敏聚合结果：

```bash
.venv/bin/python eval/aggregate_manual_reviews.py \
  eval/reviews/private/2026-07-14-core-v1-complete-manual-review.jsonl \
  --expected-case-count 25 \
  --output eval/results/manual_review_v1.jsonl
```

历史 `manual_review_v1.jsonl` 对 25 个 V4.6 case 的状态覆盖率为 `1.0`：16 个合同成功 case 可做语义审核，8 个合同失败，1 个因上游 Event 失败跳过。16 个适用 case 为 `10 supported / 4 partially_supported / 2 unsupported`；41 条适用 claim 为 `34 supported / 4 partially_supported / 3 unsupported`；14 个适用 citation 均正确。其状态为 `complete_case_accounting_with_contract_failures`，表示人工归因完整，但不能把 9 个无语义输出的 case 当成质量通过。

人工审核发现的关键失败包括：`OCR-002` 把 repair 指令当作 answer 返回且仍获 HTTP 200；`SRH-002` 因上游未生成徒步 Event 而返回空结果，但原运行器只按 HTTP 200 计为合同通过；`EVT-001` 缺少完整有序步骤表达；`EVT-002` 对第三张舞台图的 source coverage 不足。相关修复继续由问题日志和 `OPEN-004/005/008` 跟踪。

2026-07-15 P1 修复：QA repair 输出增加内部指令泄漏检测，Prompt/缓存版本升级为 `visual_qa_v2`；真实 fixture 为 Search 和相关 Answer 声明上游 Event alias 依赖及最小语义断言。runner 现在分别统计 HTTP contract 与 `semantic_assertion_applicable/passed/failed`，上游 Event 缺失时将 Search/Answer 标为 `skipped_upstream_failure`。这不会改写上面的历史人工基线，必须在网络恢复后的新运行文件中验证。

### MiniCPM-o-4.5 完整同模型基线

认证后的 Provider catalog 已不再包含 `MiniCPM-V-4.6-Instruct`，当前唯一 MiniCPM 模型为 `MiniCPM-o-4.5`。历史 `manual_review_v1.jsonl` 保留为 V4.6 时代的失败归因，不覆盖、不与新模型混算。新模型使用宿主机隔离 API、独立 `/tmp` SQLite 和同一 25-case fixture 完成运行，25/25 均通过 HTTP/结构合同。

公开脱敏结果保存在 `results/manual_review_minicpmo45_v1.jsonl`，header 明确包含 `provider=minicpm_v` 与 `model=MiniCPM-o-4.5`。人工结果为：13 supported / 11 partially supported / 1 unsupported；49 条 claim 为 34 supported / 8 partially supported / 7 unsupported；23/25 citation 正确。case fully-supported rate 为 `0.52`，claim fully-supported rate 为 `0.6939`，citation correctness 为 `0.92`，状态为 `complete_manual_review_baseline`。

主要失败边界：`EVT-004` 将四张仅物类相同的柑橘图合为一个 Event；`OCR-002` 不再泄漏 repair 指令但仍把未知发生状态写成“尚未发生”；`EVT-001` 的奶液/咖啡液顺序错误传播到三种 Diary 和 `ANS-001`；`ANS-003` 文本拒答但结构上仍宣称证据充分。`EVT-003 -> TML-003 -> SRH-002` 在多 Event alias 修复后分别达到四类独立、4->4 无合并、徒步结果 rank 1。

### Day 14 P1 定向回归（历史中间结果）

`visual_qa_v3`、`event_extraction_v6` 与 `memory_answer_v2` 针对上述失败增加计划发生状态、全输入 source coverage、主题聚合拆分、uncertain activity 降级、拒答状态一致性和无顺序证据回答合同。公开脱敏回归结果保存在 `results/manual_review_day14_p1_v6.jsonl`，只覆盖 8 个目标 case，不能与 25-case 全量基线直接混算。

8/8 case 通过合同并完成人工审核：5 supported / 3 partially supported / 0 unsupported；20 条 claim 为 17 supported / 1 partially supported / 2 unsupported；7/8 citation 正确。`EVT-004` 已从一个错误聚合变为四个单来源 Event，`ANS-003` 正确拒答且零引用，`ANS-001` 保留全部可见动作并明确顺序未知。该中间审核曾把 `OCR-003` 气泡内的 `1019` 误标为 UI `10:19`；后续重新浏览原图确认真实 UI 时间为“昨天 15:39”，`1019` 是消息正文，旧结论不得继续引用。

### Day 14 v7 完整回归

最终版本为 `visual_qa_v4 / event_extraction_v7 / diary_*_v2 / memory_answer_v2`。完整 25-case 主批次保留原始失败记录，`ANS-003/004` 与三种 Diary 通过新的隔离运行复测；合并审核 header 明确记录所有来源，不覆盖历史 checkpoint。

公开脱敏结果保存在 `results/manual_review_day14_v7_full.jsonl`：25/25 最终合同状态为 passed；21 supported / 4 partially supported / 0 unsupported；49 条 claim 为 45 supported / 4 partially supported / 0 unsupported；25/25 citation 正确。case fully-supported rate 为 `0.84`，claim fully-supported rate 为 `0.9184`。

v7 增加 `sequence_edges`，模型输出的伪 `captured_at` 边不被采信，视觉状态边必须明确比较前后画面中同一对象的状态；本轮模型没有为拿铁生成可通过该门槛的局部顺序，因此仍安全标记顺序未知。Diary v2 同时校验伪顺序和缺失顺序不确定性；主观问题、无关电影问题与程序性步骤问题分别增加服务层拒答、查询锚点和动作证据门槛。

## 素材登记与人工标注

- [`fixtures/assets_manifest_v1.jsonl`](fixtures/assets_manifest_v1.jsonl) 登记当前 `pictures/` 下 27 张候选素材；登记仅依据路径与文件名，不代表已经读取图片。
- [`annotations/annotation-template-v1.md`](annotations/annotation-template-v1.md) 定义隐私/来源审核、单图 VQA、OCR、连续 Event、不可合并反例和 Memory Answer 的人工标注字段。
- [`annotations/review-manifest-v1.json`](annotations/review-manifest-v1.json) 记录本轮已授权的视觉审查范围和私有评测边界；[`annotations/ground-truth-v1.md`](annotations/ground-truth-v1.md) 保存按图的初始事实、禁止脑补与 Event 分组标注。

## 私有真实 Provider 运行

[`fixtures/real_core_v1.jsonl`](fixtures/real_core_v1.jsonl) 将上述标注组织为 25 条真实 API case；它只引用本地路径和稳定的评测 asset ID。运行器默认只检查计划：

```bash
.venv/bin/python eval/run_real_core_eval.py
```

在所有者已授权相关图片上传至远程 Provider 的前提下，才执行：

```bash
.venv/bin/python eval/run_real_core_eval.py --execute
```

运行结果不存图片、问答正文、OCR 文本、原始模型输出或 API Key，只记录状态、数量、策略与延迟；每条成功 case 仍须按 `ground-truth-v1.md` 人工检查 grounding，不能把 HTTP 200 误称为语义正确。

首轮真实运行已保存为 `results/real_core_v1.jsonl`。它记录 10 条 HTTP 合同通过和 15 条失败；该差异是当前模型合同可靠性与上游可用性的基线，不是语义准确率或 grounding 分数。

2026-07-13 修复验证：`VQA-002` 曾先后出现 citation 元素不是对象、修复回合遗漏 `confidence` 两种结构合同错误。Provider 客户端现仅对**缺失**的 `confidence` 保守默认 `low`，仍严格要求 citation 为带 `asset_id` 与 `evidence` 的对象；同一私有 case 的修复后结果保存为 `results/real_core_v1_vqa002_retry3.jsonl`，HTTP 合同通过，仍需人工按事实标注审核。失败诊断只记录字段路径、类型、长度和 token 数，不保存模型原文。

若上游有频率限制，使用显式节流和一次可恢复重试，例如：

```bash
.venv/bin/python eval/run_real_core_eval.py --execute --model-call-delay-seconds 8 --retry-backoff-seconds 30
```

一次可恢复重试同时覆盖 HTTP `429/503` 和 MemoLens 响应体显式声明的 `retryable=true`；`provider_rejected_request` 等不可重试错误不会反复发送。若 fixture 声明的 Event alias 未生成，下游 case 会跳过而不是制造空结果“通过”。

可以对单条 case 做隔离复测，避免前置失败影响结果归因：

```bash
.venv/bin/python eval/run_real_core_eval.py --execute --case-id VQA-002 --output eval/results/real_core_v1_vqa002_retry.jsonl
```

若 Event 抽取失败，依赖其 ID 的 Timeline/Diary/Search/Answer case 会记录为 `skipped_upstream_failure`，不再错误归类为功能失败或空结果通过。

### 隔离的私有真实评测

不要在日常开发容器的持久数据库上进行最终 Search / Memory Answer 指标评测：旧 Event、Diary 和缓存会污染检索候选。使用独立端口和独立 Docker named volume 启动评测环境；它读取同一 `.env` 中的 Provider 配置，但不会挂载或删除开发环境的 `memolens-data` 卷：

```bash
docker compose -p memolens-eval -f docker-compose.yml -f docker-compose.eval.yml up -d --build
```

评测 API 默认在 `http://127.0.0.1:8001`。每批使用新的、被 Git 忽略的私有审核文件：

```bash
.venv/bin/python eval/run_real_core_eval.py --execute \
  --base-url http://127.0.0.1:8001 \
  --case-id VQA-001 --case-id VQA-003 \
  --model-call-delay-seconds 8 --retry-backoff-seconds 30 \
  --output eval/results/real_core_v1_batch_a.jsonl \
  --private-review-output eval/reviews/private/2026-07-13-batch-a.jsonl
```

评测 compose 不覆盖 `HTTP_PROXY/HTTPS_PROXY`，代理统一由 Docker Desktop 管理。换 Wi-Fi、移动热点或代理软件配置后，应先在 Docker Desktop 选择有效的 System Proxy，并把 Containers Proxy 设置为与宿主机一致，再重新创建 eval 容器。不要把代理地址或凭据写入 `.env`、compose 文件、运行日志或仓库。

可以只检查代理是否配置，不输出地址：

```bash
docker info --format '{{if .HTTPProxy}}HTTPProxy=configured{{else}}HTTPProxy=empty{{end}} {{if .HTTPSProxy}}HTTPSProxy=configured{{else}}HTTPSProxy=empty{{end}}'
```

公开的 `results/*.jsonl` 仍只保留状态和计数。`reviews/private/*.jsonl` 才含成功 API 的回答文字与引用，以及初始为 `pending` 的人工审核字段；它不含图片、请求 payload、提示词或 API Key，且严禁提交或公开。人工审核规则见 [`reviews/README.md`](reviews/README.md)。

运行器会在每条 case 后原子写 checkpoint。若公开结果末行是 `incomplete_run_checkpoint` 或私有文件头 `complete=false`，则只审核已完成的成功 case；剩余 case 用新的输出文件分批重跑，不能把 checkpoint 当作完整批次结果。
