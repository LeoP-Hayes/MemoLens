# MemoLens 待解决问题日志

用于维护尚未解决的问题、未来优化方向和候选新功能。进入当前迭代前，必须明确用户价值、触发条件和验收标准；仅有想法但没有验证依据的内容保留在 `候选`。

## 状态与优先级

- 状态：`候选` / `待调研` / `已排期` / `进行中` / `暂缓` / `关闭`
- 优先级：`P0` 阻塞主链路；`P1` 显著影响质量；`P2` 优化项；`P3` 探索项

## 条目模板

### OPEN-NNN：问题或功能名称

- **类型**：问题 / 优化 / 新功能 / 技术债 / 实验
- **状态**：候选
- **优先级**：P2
- **提出日期**：YYYY-MM-DD
- **用户价值或问题**：为什么值得做，影响谁。
- **当前证据**：用户反馈、失败案例、指标或技术限制；没有证据时明确写“待验证”。
- **候选方案**：可能的实现路径与主要取舍。
- **触发条件**：满足什么条件后才投入开发。
- **验收标准**：可量化或可观察的完成定义。
- **工作量/依赖**：粗略规模、前置依赖和风险。
- **下一步**：一个可执行的最小动作及负责人。
- **关联项**：Issue / PR / benchmark / 设计文档链接。

---

## 初始待解决项

### OPEN-015：上游多模态适配器贡献的目标验证与所有者授权

- **类型**：技术债 / 开源协作
- **状态**：候选
- **优先级**：P3
- **提出日期**：2026-07-16
- **用户价值或问题**：Day 27 已准备一个网络无关的多模态消息 schema + Mock 示例提案，但尚未确认具体上游项目是否需要该改动；未经授权向外部仓库创建 Issue、Fork 或 PR 会扩大项目边界。
- **当前证据**：`docs/governance/upstream-pr-proposal.md` 定义了小型、可测试、无凭据/私有素材的骨架；当前没有外部 Issue、Fork、分支或 PR，因而没有维护者需求信号。
- **候选方案**：获得授权后审阅目标项目的贡献指南和已有 Issue；发现已有等价能力则放弃；若存在最小缺口，按上游规范独立实现一个 Mock-only 文档/测试改动。
- **触发条件**：项目所有者明确同意对外协作，并指定或同意先调研一个候选上游项目。
- **验收标准**：目标仓库当前政策、许可证和重复性完成核对；贡献不含 MemoLens 专有信息；上游测试通过；PR 是否创建及维护者反馈被如实记录。
- **工作量/依赖**：小到中；依赖所有者授权、目标仓库实时状态和维护者接受范围。
- **下一步**：保持本地提案不变；收到授权后再读取目标仓库的最新贡献约定并决定是否创建独立工作目录。
- **关联项**：`docs/governance/upstream-pr-proposal.md`、`ISSUE-20260716-019`。

### OPEN-014：对外 benchmark 的性能指标口径与回归阈值

- **类型**：优化 / 可观测性
- **状态**：候选
- **优先级**：P2
- **提出日期**：2026-07-16
- **用户价值或问题**：Day 25 已证明 `core_v2` 的 Mock 合同与缓存计数稳定，但 wall-clock 和 case 耗时受宿主机调度影响；若没有口径和阈值，后续报告可能把回归观察误写成服务容量或把正常抖动误报为回归。
- **当前证据**：五轮 50-case 运行的稳定快照完全一致，整批 wall-clock P50/P95 为 `1883.397/1945.657 ms`，每轮 case P95 在 `49.965–57.169 ms`；所有结果均标记为 host-dependent、network disabled、Mock only。
- **候选方案**：Mock 仅使用稳定快照与失败数作为阻断门；为固定开发环境建立宽松的耗时告警区间；外部 Provider 另按模型、图片尺寸、网络和价格版本分组报告，禁止合并为单一“系统性能”。
- **触发条件**：Day 26 生成公开 benchmark 或 CI 需要性能回归信号时。
- **验收标准**：benchmark 表格具有明确 scope；Mock 与外部 Provider 指标不混算；耗时阈值有运行次数、硬件/系统信息和误报处理说明；失败分类优先于单次耗时作为阻断条件。
- **工作量/依赖**：小到中；依赖 Day 24 Provider 基线、CI 环境选择与展示目标。
- **下一步**：Day 26 已生成范围分离表格；Day 27 仅决定是否在 CI 中启用不阻断的 Mock 耗时告警，不能把它升级为容量门槛。
- **关联项**：`eval/run_day25_mock_observation.py`、`eval/results/day25_core_v2_mock_observation.jsonl`、`docs/reports/week-4-day-25.md`、`OPEN-013`。

### OPEN-013：外部 Provider 成本单价与账单对账

- **类型**：优化 / 可观测性
- **状态**：候选
- **优先级**：P2
- **提出日期**：2026-07-16
- **用户价值或问题**：Day 24 已能记录真实调用 token、延迟与缓存，但当前 Provider 的输入/输出单价配置为 `0`，`estimated_cost_usd=0` 不能代表实际账单成本。
- **当前证据**：公开合成 Day 24 基线记录 3 个冷调用、1 次缓存复用、`1755/325` 输入/输出 token；结果文件明确显示估算成本为 0 且单价来源未配置。
- **候选方案**：由用户维护 Provider 价格配置；增加价格版本与生效日期；或只报告 token、将成本标为 unavailable，直到可验证账单数据存在。
- **触发条件**：需要比较多个外部 Provider 的成本，或准备对外展示单任务成本指标时。
- **验收标准**：每份真实 Provider 结果都记录价格版本/货币/单价来源；缺失价格时明确为 unavailable，不显示为免费；抽样调用可与 Provider 账单或官方价格表对账。
- **工作量/依赖**：小到中；依赖 Provider 定价信息、模型版本和账单口径。
- **下一步**：在 Day 26 benchmark 前由所有者确认允许使用的价格来源与币种，再决定填充单价或保留成本不可用。
- **关联项**：`eval/run_day24_external_provider.py`、`eval/results/day24_external_provider_external_network.jsonl`、`docs/reports/week-4-day-24.md`。

### OPEN-012：逐条数据删除与保留策略

- **类型**：新功能 / 隐私
- **状态**：候选
- **优先级**：P1
- **提出日期**：2026-07-15
- **用户价值或问题**：当前只能按隔离环境整体删除 Docker volume 或本地数据目录；真实个人记忆场景需要可验证地删除单个 Asset、Event、Diary 及其派生数据，且不能留下文件、cache、index 或孤立引用。
- **当前证据**：Day 20 数据盘点确认后端没有公开 DELETE API、自动保留期或容量清理；SQLite 使用多处 `ON DELETE RESTRICT` 保护证据关系，原图/processed 文件位于数据库外，`response_cache`、`memory_documents` 和 `memory_answer_runs` 也有独立生命周期。
- **候选方案**：先定义以 Asset 或用户记忆为单位的删除语义和审计策略，再实现事务式关系清理、cache 失效、索引重建、文件 tombstone/补偿任务；为自动保留期增加 dry-run、容量报告和可配置门槛。
- **触发条件**：开始用真实个人数据长期运行、进入多用户/公开部署或发布隐私承诺前。
- **验收标准**：删除后原图、processed、业务关系、cache 和 index 均不可检索；部分失败可重试且不会破坏未删除证据；审计明确保留什么、不保留什么；端到端测试覆盖共享 Asset 与并发失败。
- **工作量/依赖**：中到大；依赖认证/所有权模型、文件与数据库跨介质一致性和审计保留决策。
- **下一步**：在 v0.2 设计中先提交删除语义 ADR 和失败矩阵，不直接暴露危险的文件删除端点。
- **关联项**：`docs/privacy-and-data.md`、`backend/app/db.py`、`backend/app/services/media.py`、`OPEN-010`。

### OPEN-011：建立首个安全 Git 基线与版本标签

- **类型**：技术债 / 发布
- **状态**：关闭
- **优先级**：P1
- **提出日期**：2026-07-15
- **用户价值或问题**：Day 19 需要固定提交哈希；首次公开历史还必须排除 `.env`、私有图片、私有 review、真实重试原文和本地构建产物。
- **当前证据**：已建立 `01dfae5` 安全初始提交，干净 worktree 验证通过后创建 annotated `v0.1.0-mvp` tag（指向 `52378e2`）。`scripts/check_mvp_candidate.py --require-git-head` 通过，且 Docker Mock Quick Start、后端、Day 19 和 iOS 均在干净检出通过。
- **候选方案**：先审计 `.gitignore`、tracked candidate 和敏感/大文件，再建立 sanitized initial commit；或将公开源码迁移到干净仓库后创建 `v0.1.0-mvp` tag。
- **触发条件**：Day 20 隐私/开源文档和公开素材清单已完成；Day 21 MVP candidate 前执行。
- **验收标准**：`.env`、data、私有图片、私有 review、DerivedData 和 Key 不进入历史；首个 commit 可从干净 clone 启动 Mock、运行 pytest/eval；后续评测 header 能记录真实 commit SHA。
- **工作量/依赖**：已完成；依赖 Day 20 隐私边界、公开素材清单和全仓 secret/size 审计。
- **下一步**：后续版本 tag 继续运行候选审计与 clean checkout 验证，不重开本项。
- **关联项**：`eval/run_day19_eval.py`、`docs/reports/week-3-day-19.md`、Day 20、Day 21。

### OPEN-010：受控缩略图与原始 Asset 查看

- **类型**：新功能 / 隐私
- **状态**：候选
- **优先级**：P2
- **提出日期**：2026-07-15
- **用户价值或问题**：Day 18 记忆页可以从 Event 跳到 Asset 元数据，但后端没有文件读取 API，历史来源无法像本次会话引用一样显示真实缩略图或原图。
- **当前证据**：本次 Live Integration 已验证 `GET /assets/{id}` 元数据；原始路径只存在服务端数据库，客户端不应拼接或猜测磁盘路径。开发 API 当前也没有用户认证。
- **候选方案**：提供经过认证的缩略图派生接口；使用短期签名 URL；或只允许回环环境读取，并增加 MIME、范围请求、缓存和访问审计。
- **触发条件**：进入真实设备长期记忆浏览，且认证/本地访问边界明确后投入。
- **验收标准**：客户端只能读取自己有权访问的 Asset；不暴露服务端路径；缩略图有尺寸上限和缓存；删除 Asset 后链接失效；来源引用自动化可回看真实图像。
- **工作量/依赖**：中；依赖认证决策、派生文件生命周期和隐私威胁模型。
- **下一步**：Day 20 已明确当前无下载路由；v0.2 先完成鉴权/所有权威胁模型，再选择受控缩略图方案。
- **关联项**：`Day18View.swift`、`backend/app/main.py`、`docs/reports/week-3-day-18.md`。

### OPEN-009：Starlette TestClient 与完整依赖锁迁移

- **类型**：技术债 / 安全维护
- **状态**：候选
- **优先级**：P2
- **提出日期**：2026-07-15
- **用户价值或问题**：当前 181 项后端测试全部通过，但 Starlette 提示传统 `httpx` TestClient 兼容层将迁移到 `httpx2`；项目也尚未提交跨平台、带 hash 的完整 transitive lock。
- **当前证据**：FastAPI/Starlette 回归只产生这一条非阻塞 deprecation warning；`pip-audit` 当前为 0 个已知漏洞，直接依赖已有版本范围。
- **候选方案**：单独迁移测试客户端到 `httpx2`，Provider 继续使用稳定的 `httpx`；同时用 pip-tools/uv 生成按平台验证的 hash lock 和 CI 漏洞扫描。
- **触发条件**：Starlette 删除兼容层、Day 20 固化 Quick Start，或 Day 27 建立 CI 时。
- **验收标准**：测试无该 deprecation warning；Provider 网络回归不变；干净 Python 3.11/3.13 与 Linux arm64 环境可从 lock 重建；CI 中 pip-audit 通过。
- **工作量/依赖**：小到中；依赖 `httpx2` API 稳定性、跨平台 wheel 和 CI 环境。
- **下一步**：先做隔离分支验证，禁止通过全局替换 `httpx` 破坏 Provider 客户端。
- **关联项**：`backend/pyproject.toml`、`backend/tests/`、`backend/app/providers/openai_compatible.py`。

### OPEN-004：视觉事实与场景推测分离

- **类型**：优化
- **状态**：已缓解
- **优先级**：P1
- **提出日期**：2026-07-11
- **用户价值或问题**：避免把“画面有键盘”写成“用户正在工作或学习”，降低视觉问答和日记中的无依据断言。
- **当前证据**：Day 14 v7 完整回归的 49 条 claim 为 45 supported / 4 partially supported / 0 unsupported。`visual_qa_v4` 保留计划/沟通与实际发生的边界；重新浏览 `OCR-003` 原图确认 `1019` 位于消息气泡内，真实 UI 时间是“昨天 15:39”，旧人工标注已纠正。剩余 partial 主要是 VQA 对内容物、年龄、服装和小包装用途的类别描述过度具体。
- **候选方案**：强化提示；拆分 `visible_facts`/`inferences`；推测词检测后重试；加入 grounding 判别步骤。
- **触发条件**：立即进入第二周事件 schema 与评测样例设计。
- **验收标准**：固定反例集上的无依据断言率达到预设阈值，且证据不足问题能够拒答或降为低置信度。
- **工作量/依赖**：中；依赖反例标注、响应 schema 调整和回归评测。
- **下一步**：增加对象类别置信度与 OCR evidence span；把“可见外观”和“推测类别”分开评分，保留 `OCR-002/003` 为正向回归。

### OPEN-005：Grounded fallback 证据覆盖与语义规范化

- **类型**：优化
- **状态**：已缓解
- **优先级**：P1
- **提出日期**：2026-07-12
- **用户价值或问题**：fallback 虽能稳定生成并持久化 Event，但若只引用少量素材或 activity 超出 citation 覆盖，下游 Diary 仍可能把未充分支持的概括写成用户经历。
- **当前证据**：`event_extraction_v7` 完整回归中 `EVT-002/003/004` 均为 supported；fallback 保留全部来源，矛盾的局部顺序断言已清理。`sequence_edges` 已进入领域模型、SQLite migration v5、Timeline 和 Memory Index；伪 `captured_at` 与流程常识边会被删除。`EVT-001` 安全保留 6/6 来源和顺序未知，但本轮没有召回可验证的奶液 -> 咖啡液状态边，因此仍为 partially supported。
- **候选方案**：设置最小引用覆盖率；要求 answer 的每个动作可由 citation evidence 对齐；将 `no/none/无/没有` 规范化为 null；在用户身份注册完成前禁止生成 “the user”；Day 14 引入人工 grounding 判分。
- **触发条件**：Day 14 核心评测集建设时立即进入。
- **验收标准**：固定多图样例中 source coverage 达到预设阈值；activity 中每个动作可定位 citation；身份未注册时不声称用户本人；空 uncertainty 规范化正确。
- **工作量/依赖**：中；依赖真实多图 fixture、动作级标注和身份功能边界。
- **下一步**：增加 fact-to-source 对齐或独立的状态转换提取回合，提高严格 `sequence_edges` 的召回率；门槛保持不变，不能用常见制作流程换取表面完整顺序。`EVT-002/003/004` 保留为安全与 grouping 正向回归。
- **关联项**：`ISSUE-20260712-004`、`docs/features/event-extraction.md`、`backend/app/providers/openai_compatible.py`。

### OPEN-006：长耗时模型调用的反馈与总时延优化

- **类型**：优化 / 技术债
- **状态**：待调研
- **优先级**：P1
- **提出日期**：2026-07-12
- **用户价值或问题**：同步 Event 抽取期间 Swagger 或客户端只能持续等待，用户无法判断系统仍在工作、处于哪个阶段或是否应该重试，接近两分钟的无反馈等待会明显降低体验和信任。
- **当前证据**：五张咖啡图的真实 `event_extraction_v5` 请求成功但耗时 `98729.68 ms`，且因 `grounded_fallback` 实际进行了两阶段模型调用。当前 `MEMOLENS_MODEL_TIMEOUT_SECONDS=90` 是单次上游调用超时，v5 最多调用两次，因此单个 HTTP 请求理论上可能接近 180 秒；本次 Swagger 曾长时间显示 loading，最终并非死锁。
- **候选方案**：复用 `generation_jobs` 改为异步提交、轮询或 SSE 进度反馈；为整个抽取流程设置总时间预算而非仅设置单次调用超时；分别记录 direct/fallback 阶段耗时；对相同 Asset 集合、模型和 Prompt 版本增加幂等键或结果复用；评估图片尺寸、输出 token 和 fallback 触发率对延迟的影响。
- **触发条件**：进入真实 iOS 主流程联调前，或固定样例 P95 同步等待超过 30 秒时投入；当前先保证 Asset → Event → Timeline → Diary 主链路跑通。
- **验收标准**：提交后 1 秒内返回可观察的 job 状态或首个进度反馈；用户能区分 direct、fallback、成功和可重试失败；同一幂等请求不重复调用模型；固定真实样例记录端到端 P50/P95，并在不降低抽取成功率的前提下显著降低无反馈等待时间。
- **工作量/依赖**：中；依赖现有 `generation_jobs` 状态机、客户端轮询或 SSE、阶段级 metrics 和幂等策略。
- **下一步**：保留本次 98.7 秒调用作为性能基线；Day 11 主链路完成后设计同步 API 到异步 Job API 的兼容迁移方案。
- **关联项**：`backend/app/domain.py`、`backend/app/providers/openai_compatible.py`、`backend/app/services/events.py`、`docs/features/event-extraction.md`。

### OPEN-007：训练型多语言 embedding 与 FAISS 运行验收

- **类型**：优化 / 技术债
- **状态**：进行中
- **优先级**：P1
- **提出日期**：2026-07-12
- **用户价值或问题**：Day 12 的索引、RRF、过滤和一致性已经跑通，但默认 hashing embedding 更接近多语言词法向量，无法代表训练型 semantic retrieval；当前 Apple Silicon 开发环境也未安装 FAISS/NumPy，不能把 FAISS adapter 已实现夸大为真实后端已运行。
- **当前证据**：环境检查显示 SQLite FTS5 可用，`faiss/numpy/sentence_transformers` 均未安装；90 项自动化通过时实际向量后端为 `python_cosine`。代码已提供 FAISS `IndexFlatIP` 与稳定 Event ID mapping，强制 FAISS 且依赖缺失时会降级 FTS5。
- **候选方案**：在兼容环境安装 `backend[search-faiss]`；选择 `multilingual-e5-small` 或 `paraphrase-multilingual-MiniLM-L12-v2` 并增加 embedding adapter；保留 hashing 作为离线测试和无模型降级；比较纯 FTS、hashing hybrid、训练 embedding hybrid 的 Recall@K/延迟/索引体积。
- **触发条件**：关闭 Day 12 真实验收或开始 Day 14 RAG 评测前。
- **验收标准**：真实后端返回 `vector_backend=faiss_flat_ip`；固定集上的索引 ID 映射与重建稳定；训练 embedding 相比 FTS 基线提高 Recall@K，且冷启动、模型体积和 P95 可接受。
- **工作量/依赖**：中；依赖 CPU 架构可用 wheel、模型下载、固定检索标注集和离线缓存策略。
- **下一步**：先在当前 Docker 架构尝试安装 `backend[search-faiss]` 并运行真实咖啡查询；若 wheel 不兼容，转到 x86_64/GPU 环境验收，不阻塞 FTS5 主链路。
- **关联项**：`backend/app/retrieval/`、`backend/app/services/memory.py`、`backend/pyproject.toml`、`docs/features/memory-search.md`。

### OPEN-008：Memory answer 的 claim-to-citation 对齐评测

- **类型**：优化 / 实验
- **状态**：已排期
- **优先级**：P1
- **提出日期**：2026-07-12
- **用户价值或问题**：Day 13 已能保证引用来自检索候选，并对空检索、日期冲突和非法引用拒答，但合法 Event 引用不自动证明回答中的每个自然语言 claim 都被 evidence 逐句支持。
- **当前证据**：`memory_answer_v2` 定向真实复测已修复两类失败：`ANS-003` 返回 `insufficient_evidence=true`、空 citations 和 low confidence；`ANS-001` 引用目标 Event、列出全部可见动作，并在 answer/uncertainty 中明确顺序无法确认。两次模型都违反顺序合同时，确定性降级只复用已引用 Event 的 visible facts，不创造事实或引用。
- **候选方案**：将回答拆为 claim 数组并为每条 claim 指定 event_ref/evidence span；增加判别模型或规则复核；Day 14 人工标注 claim-supported/partially-supported/unsupported；比较只返回 extractive answer 与生成式 answer。
- **触发条件**：Day 14 历史问答 fixture 建设时立即进入。
- **验收标准**：固定问题集统计回答正确率、引用正确率、claim 支持率和拒答正确率；unsupported claim 低于预设阈值，且无证据问题不产生用户经历。
- **工作量/依赖**：中；依赖真实问答、claim 标注、Event grounding 质量和 `OPEN-005`。
- **下一步**：把通用回答拆成 claim-to-evidence 结构并扩展到非顺序 claim；保留 `ANS-001/002/003/004` 为正反回归。拒答状态与顺序传播两个已知缺口已解决，但整体 claim 对齐指标尚不足以关闭本项。
- **关联项**：`backend/app/services/memory_answer.py`、`backend/app/prompts/memory_answer_v1.py`、`backend/tests/test_memory_answer.py`、`docs/features/memory-answer.md`。

### OPEN-000：iOS HEIC 上传兼容

- **类型**：技术债
- **状态**：待调研
- **优先级**：P1
- **提出日期**：2026-07-11
- **用户价值或问题**：iPhone 相册常见 HEIC，若客户端不转换会阻塞真实 iOS 主流程。
- **当前证据**：首周后端仅验证 JPEG/PNG/WebP，标准 Pillow 环境不能保证 HEIC 解码。
- **候选方案**：iOS 上传前转 JPEG；后端引入 `pillow-heif`；保留原图并生成 JPEG 派生文件。
- **触发条件**：第二周结束前进入 iOS 联调准备。
- **验收标准**：至少 3 个不同来源的 HEIC fixture 可上传、去重、读取尺寸并生成 JPEG 派生图。
- **工作量/依赖**：小到中；依赖真实 HEIC fixture 和 Docker/macOS 双环境验证。
- **下一步**：收集脱敏 HEIC fixture，比较客户端转换与后端解码方案。

### OPEN-001：短视频日记

- **类型**：新功能
- **状态**：候选
- **优先级**：P2
- **提出日期**：2026-07-11
- **用户价值或问题**：覆盖照片无法完整表达的连续事件。
- **当前证据**：待验证；当前 MVP 尚未证明用户对视频的需求强度。
- **候选方案**：固定间隔抽帧；镜头检测后采样；视觉摘要后再生成事件。
- **触发条件**：照片日记主链路稳定，且至少 5 个视频样例可用于评测。
- **验收标准**：60 秒以内视频可在预算内完成处理，关键事件召回和延迟达到预设基线。
- **工作量/依赖**：中；依赖 PyAV/ffmpeg、任务状态和视频评测样例。
- **下一步**：建立 5 至 10 条公开短视频 fixture 并比较两种抽帧策略。

### OPEN-002：图像向量检索

- **类型**：优化
- **状态**：待调研
- **优先级**：P2
- **提出日期**：2026-07-11
- **用户价值或问题**：支持以图搜图和文本事件抽取遗漏时的视觉召回。
- **当前证据**：待验证；MVP 先使用事件文本 + FTS5/FAISS。
- **候选方案**：OpenCLIP；SigLIP；复用 VLM 视觉编码器。
- **触发条件**：文本检索在自建集上的 Recall@K 无法达到目标，或确认以图搜图为高频需求。
- **验收标准**：在固定数据集上相对文本基线显著提高 Recall@K，且索引成本可接受。
- **工作量/依赖**：中；依赖图像检索评测集和索引版本管理。
- **下一步**：先定义 20 条以图搜图查询与相关性标签。

### OPEN-003：是否进行 MiniCPM-V LoRA

- **类型**：实验
- **状态**：候选
- **优先级**：P3
- **提出日期**：2026-07-11
- **用户价值或问题**：可能改善结构化事件抽取或特定场景识别，但也可能不如提示词和校验优化划算。
- **当前证据**：暂无明确领域缺陷，不应为展示训练而训练。
- **候选方案**：提示词/解码约束；少样本示例；LoRA；更换基线模型。
- **触发条件**：完成错误分类后，确认同类失败具有足够样本且无法通过系统方案解决。
- **验收标准**：固定测试集上目标指标有显著提升，同时不明显损害通用能力和延迟。
- **工作量/依赖**：高；依赖高质量标注集、训练和消融评测。
- **下一步**：在累计 30 个以上真实失败样例后重新评审。
