# MemoLens 每日面试复习（2026-07-14）

## 1. 题目

为什么说 `Event` 在 MemoLens 里不仅是一个数据表字段集合，更是 MiniCPM-V 和 DeepSeek 等文本模型之间的“类型化、携带证据的语义中间表示与接口契约”？

### 参考答案

因为 MemoLens 当前不是让模型直接 `图片 -> 日记`，而是先让视觉模型把原始素材抽成 `EventCreate`，再让写作模型基于 Event 生成 Diary。`EventCreate` 在 [`backend/app/domain.py`](../../backend/app/domain.py) 里明确约束了 `source_ids`、`activity`、`visible_facts`、`uncertain_claims`、`tags`、`confidence` 等字段，所以上游输出不是自由文本，而是一个能被 Pydantic 校验、能被数据库持久化、也能被下游 Diary 和 Memory Answer 复用的 typed contract。

这也是为什么可以说 MiniCPM-V 是感知专家，DeepSeek 等文本模型是写作专家。两者不是随意用自然语言“传话”，而是通过 Event 这个带证据的 typed semantic IR 交接能力。它和“专用 Agent”共享能力专门化与显式契约的思想，但当前主链路仍是有数据依赖的顺序模型级联，不是具有自主规划、工具循环和独立目标管理的严格 Multi-Agent，也不是神经网络内部路由专家的 MoE。

### 结合 MemoLens 的理解

今天代码里这条边界非常具体：`POST /api/v1/events/extract` 先产出 `EventRecord`，`POST /api/v1/diaries/generate` 和 `POST /api/v1/memory/answer` 都只消费结构化 Event 或检索后的 Event 上下文，而不是重新看图。这样做让 Day 9 的感知问题、Day 11 的写作问题、Day 13 的引用问题可以分开定位，也对应 [`interview-highlights-asset-event-diary.md`](interview-highlights-asset-event-diary.md) 里的长期核心亮点。

### 面试官可能追问

如果它不是严格 Multi-Agent，那你为什么还会借用“专用 Agent”这个类比？你会如何精确地区分 “role-specialized multi-model orchestration”、严格 Multi-Agent 和 MoE？

### 一个简短自测要点

能不能在 30 秒内同时说清三句话：`Event 是接口契约`、`当前是顺序模型级联`、`不是严格 Multi-Agent 也不是 MoE`。

---

## 2. 题目

MemoLens 为什么不直接从图片生成日记，而要坚持 `Asset -> Event -> Diary` 三层分离？

### 参考答案

直接 `图片 -> 日记` 虽然实现更短，但会把视觉事实抽取、事实/推测边界、写作风格组织和证据回溯全部耦合在一次模型输出里。这样一来，模型很容易把常识补全写成用户真实经历，改写不同风格也要重复调用视觉模型，日记段落也很难稳定回溯到原图证据。

三层分离后，`Asset` 只负责原始证据与元数据，`Event` 负责结构化视觉事实，`Diary` 只负责表达层。事实和推测通过 `visible_facts` 与 `uncertain_claims` 拆开，Diary 段落又通过 `event_ids` 和 `source_ids` 同时回链语义来源与原始素材。这样既能控幻觉，也能复用 Event 做风格重写、时间线、检索和历史问答。

### 结合 MemoLens 的理解

这个取舍不是抽象概念，而是已经落到代码和问题日志里。比如 Day 11 的 Diary 重写明确“不重新执行视觉 QA/Event 抽取”；Day 12/13 的检索和回答也都站在 Event 和 Diary 引用之上。反过来看，`OPEN-004`、`OPEN-005`、`OPEN-008` 都说明即使已经做了三层分离，grounding 质量和 claim-to-citation 对齐仍然要继续评测，所以这套设计是“降低风险”，不是“消灭所有幻觉”。

### 面试官可能追问

如果我说三层分离增加了延迟和复杂度，你怎么论证它不是 over-engineering？

### 一个简短自测要点

答题时一定要把“降低幻觉”和“支持复用/评测/检索”两类收益同时讲出来。

---

## 3. 题目

MemoLens 里为什么要让 `event_assets`、`diary_paragraph_events`、`diary_paragraph_assets` 这些关系表都保留 `position` 或段落级引用，而不是简单存一个 JSON 数组？

### 参考答案

因为这里要表达的是稳定、可查询、可追溯的关系，而不是一次性展示字符串。Event 和 Asset 是多对多：一组图片可能共同支持一个事件，一张图片也可能出现在多个 Event 里。Diary 段落与 Event、Asset 也是多对多：一段话可能综合多个事件，同时还要让 UI 能直接回看原图证据。

`position` 的价值在于数据库关系默认无序，但模型输入顺序、素材出现顺序、段落展示顺序和后续时间线解释都依赖稳定顺序。如果只存 JSON 数组，外键约束、局部查询、顺序稳定和引用校验都会更弱。

### 结合 MemoLens 的理解

这个设计在 [`domain-models.md`](../architecture/domain-models.md) 和当前 Day 8/10/11 的实现里是一致的。Day 10 的 timeline 需要利用 Event 与 Asset 的关系去做 EXIF 回退时间和可解释去重；Day 11 的 Diary 又要求每段同时能映射回 `event_ids` 与 `source_ids`。所以这里不是“为了规范而规范”，而是为了让下游 timeline、RAG、UI 证据回看都能工作。

### 面试官可能追问

如果 PostgreSQL 上线后，你会继续保留这些关系表，还是改成 JSONB？你会怎么权衡查询复杂度和演进成本？

### 一个简短自测要点

别只说“多对多”，要额外说出“段落级双引用”和“`position` 解决默认无序问题”。

---

## 4. 题目

`event_extraction_v5` 的 `direct_event -> grounded_fallback` 级联，到底解决了什么真实工程问题？它的边界又在哪里？

### 参考答案

它解决的是“小型 MLLM 能看懂图，但不稳定地一次生成复杂 Event JSON”这个真实问题。根据当前文档和问题日志，MiniCPM-V 在多图咖啡流程上可以识别设备和动作，但直接承担完整 Event JSON 时会出现缺字段、错类型、长 ID 引用失败和过度拒答等问题。因此 v5 保留直接 Event 路径；如果输出结构非法、引用非法，或模型明确说证据不足，就再走一次更简单的 Grounded VisualAnswer fallback，然后由代码把 `citations/evidence/uncertainty` 确定性适配成 Event。

它的边界是：Adapter 只做确定性映射，不创造新的视觉事实；整个业务请求最多两次模型调用；fallback 成功不等于 grounding 质量已经完美。现在 `OPEN-005` 仍明确指出，真实五图咖啡 fallback 可能只引用少量素材，却在 `activity` 里概括了更多步骤，还出现了 “the user” 身份推断和 `uncertainty="no"` 这类语义规范化问题。

### 结合 MemoLens 的理解

这题适合直接结合 [`event-extraction.md`](../features/event-extraction.md) 和 [`project-issue-log.md`](../quality/project-issue-log.md)。MemoLens 今天可以诚实说：Day 9 的工程合同与真实正向回归已经跑通，但 Day 14 还在继续评估 grounding 质量，而不是把 v5 说成“彻底解决了 Event 抽取质量问题”。

### 面试官可能追问

为什么不一开始就彻底放弃 direct path，只保留 grounded fallback？或者反过来，为什么不继续强化 prompt，让模型直接输出完整 Event？

### 一个简短自测要点

能说出一句话：`v5 解决的是结构可靠性，不是已经解决了语义 grounding 的全部问题。`

---

## 5. 题目

如果面试官追问“哪些环节可以并行，哪些环节必须顺序执行”，你应该如何基于 MemoLens 当前代码回答？

### 参考答案

当前主链路必须顺序执行的关键原因是数据依赖。`Asset -> Event -> Timeline -> Diary -> Memory Index -> Grounded Answer` 里，Diary 依赖 Event，Memory Answer 又依赖已经落库并被索引的 Event/Diary，所以这些核心阶段不能随意并行。尤其 Event 既是 typed semantic IR，也是上下游接口契约，下游没有它就没有可靠的结构化输入。

但存在可以并行的支线。比如互相独立的一组素材可以分别做 Event 抽取；同一 Event 集上可以并行做质量评审或多版本写作；Day 14 的评测运行器也可以把多个独立 case 分开执行。换句话说，MemoLens 当前是“主链路顺序级联 + 局部可并行支线”，而不是所有阶段都能天然并发。

### 结合 MemoLens 的理解

今天仓库里确实已经有能支撑这个说法的模块化分层：`backend/app/services/events.py`、`timeline.py`、`diaries.py`、`memory.py`、`memory_answer.py` 各自负责不同阶段。你可以把它说成“role-specialized orchestration”，但不要夸成“当前已经做了自治 Agent 并行协作”，因为代码里并没有独立目标规划和工具循环。

### 面试官可能追问

如果你要优先优化用户等待时间，你会先并行化哪一段？为什么不是先并行 Diary 或 Memory Answer？

### 一个简短自测要点

回答里要出现“哪些能并行”和“哪些因 Event 依赖必须顺序”这两个部分，缺一不可。

---

## 6. 题目

MemoLens 当前为什么仍以 SQLite 为主，而不是直接切 PostgreSQL？如果以后迁移，哪些设计已经为迁移做了准备？

### 参考答案

因为 MemoLens 当前仍是单用户、本地优先、强调可复现和低运维负担的阶段。SQLite 对 MVP 很合适：没有额外服务依赖，Docker 里容易复现，配合 `schema_migrations` 就能稳定演进 Day 8 之后的表结构。现在真实需求还没有逼到高并发写入、多人共享或远程部署，所以直接上 PostgreSQL 的收益不一定大于复杂度。

但这不代表没有为迁移做准备。当前领域模型已经把外键关系、关系表、幂等 `generation_jobs`、版本化 migration 和事实源/派生索引分清楚了。比如 Day 12 的 `memory_documents` 明确是可重建派生数据，不承担唯一事实源职责；这会让未来迁移更清晰。

### 结合 MemoLens 的理解

这题可以顺带提一个很好的工程意识：今天代码里已经有 SQLite 友好的 schema 设计，但并没有真实验证 PostgreSQL 迁移，所以不要说成“已经支持双后端无缝切换”。更准确的说法是：当前设计有利于未来迁移，但 PostgreSQL 仍属于后续演进方向，而不是今天已验收完成的能力。

### 面试官可能追问

如果你明天就要支持多人共享与远程部署，除了数据库替换，你最先担心的三个工程问题是什么？

### 一个简短自测要点

记住一句边界表达：`当前选择 SQLite 是阶段性最优，不是永久排斥 PostgreSQL。`

---

## 7. 题目

为什么说 `confidence` 不能被当成“真实概率”，以及 MemoLens 当前对 `confidence` 的处理暴露了哪些边界？

### 参考答案

因为模型给出的 `confidence` 本质上是系统质量信号，不是经过统计校准后的真实概率。没有固定评测集、标注标准和 calibration 之前，`0.9` 不能被解释成“90% 真的正确”。在 MemoLens 里，`EventCreate.confidence` 只被约束为 `0~1`；而 QA/Memory Answer 则使用 `high/medium/low` 这类离散等级。

当前代码和问题日志也说明了这种边界。比如 QA 最近修复的是“修复回合遗漏 `confidence` 导致整个合法回答失败”，因此系统只对缺失 `confidence` 提供保守兼容，而不会因此补造 citation 或事实。另一方面，`OPEN-004`、`OPEN-008` 仍要求 Day 14 继续评估无依据断言率和 claim 支持率，这说明高 `confidence` 绝不等于 grounded quality 已经可靠。

### 结合 MemoLens 的理解

今天讲这题时，最好把 2026-07-13 新增的问题日志拿出来：当前修复策略是只对非事实字段做窄兼容，保持 evidence 边界不变。这正好体现 MemoLens 的工程原则是“代码负责合同与安全边界，模型负责感知或生成，但不允许因为字段缺失就放松证据约束”。

### 面试官可能追问

如果你要在 Day 14 后真正校准 `confidence`，你会如何设计数据集、指标和回归门槛？

### 一个简短自测要点

务必主动说：`confidence 是质量信号，不是校准后的统计概率。`

---

## 8. 题目

Day 13 的 `POST /api/v1/memory/answer` 为什么要把 Event 的 `id/created_at/updated_at` 从模型上下文里剔除？这背后反映了什么 RAG 原则？

### 参考答案

因为存储元数据不是业务证据。MemoLens 真实踩过一个坑：回答“我在 2026-07-12 什么时候练习制作咖啡”时，模型把 Event 的 `created_at` 误当成经历开始时间。这个问题不是检索没命中，而是把“数据库存储时间”错当成“用户经历时间”。所以现在 Day 13 的上下文明确排除了 `id/created_at/updated_at`，并要求时间只能来自 Event `start_time/end_time` 或 searchable text 中由 Asset EXIF 推导出的时间。

它反映的 RAG 原则是：送进模型的上下文不应只是“越多越好”，而要区分业务证据和存储噪声。否则即使引用合法，回答也可能被无关字段污染。

### 结合 MemoLens 的理解

这题特别适合体现你对 grounded answer 的理解深度。MemoLens 当前能诚实说：Day 13 的回答链路、引用映射和拒答边界已经实现并验收，但 `OPEN-008` 仍在追踪“每个 natural language claim 是否逐句被 evidence 支持”。也就是说，当前系统已经控制住一类 metadata leakage，但还没有完成全部 claim-level grounding 证明。

### 面试官可能追问

如果未来还出现别的 metadata leakage，你会优先从 Prompt、DTO 结构还是后处理规则哪个层面修？

### 一个简短自测要点

记住这个例子：`created_at` 是存储时间，不是经历时间。

---

## 9. 题目

MemoLens 最近新增的 QA 修复为什么只在缺失 `confidence` 时做保守默认，而不去本地猜测 citation 或 evidence？

### 参考答案

因为两者的风险级别不同。`confidence` 缺失属于非事实字段缺失，可以用保守默认值兜底，不会凭空创造新的视觉结论；但 citation 和 evidence 是 grounded 边界本身，如果本地去猜，等于应用层在替模型伪造证据链，反而破坏了最重要的可信性约束。

所以当前修复策略是：补一个保守 `confidence`，但仍然严格要求 citation 必须是包含合法 `asset_id` 和 `evidence` 的对象。这个思路和 Event 路径里的做法一致，即代码可以负责合同、诊断和安全兼容，但不能替模型编造视觉事实。

### 结合 MemoLens 的理解

这题可以直接引用 [`project-issue-log.md`](../quality/project-issue-log.md) 里 2026-07-13 的问题。今天本地 `pytest` 和 `ruff` 都通过，说明这类合同兼容已经被自动化覆盖，但它仍不是“QA 语义质量彻底解决”的同义词，后面仍要做 grounding 审核。

### 面试官可能追问

如果模型下次缺的是 `answer` 本身，或者 citation 是字符串而不是对象，你还会继续做类似兜底吗？

### 一个简短自测要点

答题时一定要把“代码不能创造证据”这句话说出来。

---

## 10. 题目

如果让你用 2 分钟总结 MemoLens 当前真实进度、亮点和未完成边界，你会怎么讲？

### 参考答案

我会先说 MemoLens 是一个面向 iOS 的多模态个人记忆助手，当前后端主线已经从 `Asset -> Event -> Diary` 扩展到 `Asset -> Event -> Timeline -> Diary -> Memory Index -> Grounded Answer`。其中最核心的设计亮点是 Event 作为类型化、携带证据的语义中间表示，把 MiniCPM-V 这类感知模型和 DeepSeek 等写作模型解耦，并把幻觉控制、证据追踪、风格复用和检索/RAG 收益落在同一套数据合同上。

然后我会讲当前真实完成项：Asset/Event/Diary schema、`POST /api/v1/events/extract`、`/api/v1/events/timeline`、Diary 三风格生成与重写、`/api/v1/memory/search`、`/api/v1/memory/answer`、问题日志里的多次真实回归修复，以及今天本地 `pytest`/`ruff` 都通过。最后明确边界：Day 14 评测仍在进行，`OPEN-004/005/008` 这类 grounding、claim 支持率与语义质量问题还没有被宣称关闭，SQLite 到 PostgreSQL、训练型 embedding + FAISS、异步长任务反馈等也属于后续演进，不应夸成已完成。

### 结合 MemoLens 的理解

这题的关键不是把功能念一遍，而是把“已实现”“评测中”“计划中”三层边界讲清楚。MemoLens 当前最有说服力的地方，不是声称全能，而是能展示出真实问题日志、真实回归、稳定合同和诚实的未完成项。

### 面试官可能追问

如果只允许你保留一个最能体现工程深度的亮点，你会选什么？为什么不是“我接了很多模型和很多接口”？

### 一个简短自测要点

2 分钟表达里必须同时出现：`核心亮点`、`真实已完成`、`仍未完成边界`。
