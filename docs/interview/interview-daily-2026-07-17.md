# MemoLens 每日面试复习（2026-07-17）

## 1. 题目

如果面试官让你“贴着代码讲清楚 Asset / Event / Diary 三层模型”，你应该如何结合 `AssetResponse`、`EventCreate`、`DiaryCreate` 和关系表来回答？

### 参考答案

可以从“证据身份层、结构化事实层、表达层”三个层次讲。当前代码里：

- `backend/app/schemas.py` 的 `AssetResponse` 负责素材身份与状态，核心字段包括 `id`、`sha256`、`captured_at`、`processing_status`、`failure_code`、`deduplicated`。
- `backend/app/domain.py` 的 `EventCreate` 负责结构化事实，核心字段包括 `source_ids`、`activity`、`visible_facts`、`uncertain_claims`、`sequence_edges`、`tags`、`confidence`，并且校验时间范围、事实/推测不重叠、顺序边必须引用本 Event 的素材且不能成环。
- `DiaryCreate` 负责表达层，字段包括 `style`、`body`、`prompt_version`、`provider`、`model`、`paragraphs`、`conflicts`；每个 `DiaryParagraphCreate` 都要求同时带 `event_ids` 和 `source_ids`。

数据库关系上，`Event` 和 `Asset` 是多对多，`Diary` 和段落是一对多，段落再分别和 `Event`、`Asset` 做多对多。关系表保留 `position`，是因为素材顺序和段落引用顺序都属于证据的一部分，不能交给数据库默认无序集合语义。

### 结合 MemoLens 的理解

这题要体现的是：MemoLens 不是只画了一张 `Asset -> Event -> Diary` 的架构图，而是真的把三层边界落到了 Pydantic schema、数据库关系和接口合同里。尤其是 `EventCreate` 的显式校验，说明 `Event` 不是自由文本缓存，而是 typed semantic IR。

### 面试官可能追问

如果以后要支持删除单个 Asset，你最担心会破坏哪一层关系？为什么？

### 一个简短自测要点

背熟三层职责：`Asset 是证据身份，Event 是结构化事实，Diary 是表达层。`

---

## 2. 题目

为什么 MemoLens 到 `v0.1.0` 仍坚持“不直接图片到日记”，而是把 `visible_facts` 和 `uncertain_claims` 强行拆开？

### 参考答案

因为一旦允许模型直接从图片生成日记，系统就很难分清哪些内容是看见的，哪些内容只是合理猜测。MemoLens 当前通过 `EventCreate` 把 `visible_facts` 与 `uncertain_claims` 分开，并且要求 `visible_facts` 和 `uncertain_claims` 不能重叠，这样下游的 Diary、Timeline、Memory Answer 才知道哪些东西能当事实使用，哪些只能保守表达。

这带来四个直接收益：

- 降低幻觉，把“看起来像在学习”与“画面里有电脑和咖啡”区分开。
- 风格重写时复用 Event，不重复进行昂贵的视觉调用。
- 后续 RAG 和历史问答能按结构化字段检索，而不是只搜自由文本。
- 评测时能分别看 schema pass、citation correctness 和 claim support，而不是所有错误混在一起。

### 结合 MemoLens 的理解

`docs/interview/interview-highlights-asset-event-diary.md` 讲得很清楚：三层分离的核心不是“多写几张表”，而是从数据模型层建立 evidence boundary。到今天这个版本，系统已经有 Timeline、Diary、Memory Answer 和 benchmark；如果前面不做事实/推测分离，后面这些链路都会一起被污染。

### 面试官可能追问

如果模型把一句半事实半推测的话一起吐出来，你会让 schema 放行再下游处理，还是在 Event 层就强制拆开？

### 一个简短自测要点

一句话答法：`事实与推测不分层，后续所有 grounded 能力都会变脏。`

---

## 3. 题目

如果你要用 30 秒解释 MemoLens 的核心亮点，同时区分它和严格 Multi-Agent、MoE 的区别，你会怎么说？

### 参考答案

我会这样说：

“MemoLens 是一个有证据约束的复合 AI 系统。MiniCPM-V 这类视觉模型是感知专家，DeepSeek 这类文本模型是写作专家，中间通过 `Event` 这个类型化、携带证据的语义中间表示交接。它和专用 Agent 方法一样强调能力专门化和显式契约，但当前主链路仍然是 `Asset -> Event -> Timeline -> Diary -> Memory Index -> Grounded Answer` 的顺序模型级联，不是具有自主规划和工具循环的严格 Multi-Agent，也不是神经网络内部路由专家的 MoE。”

### 结合 MemoLens 的理解

这题不能只背术语，必须结合仓库现状。当前确实已经存在角色专门化、显式 contract、阶段性故障隔离和独立评测，但没有自主 agent planning，也没有模型内部 expert router。所以更准确的说法是 `Evidence-grounded Compound AI System` 或 `Role-specialized Multi-model Orchestration`。

### 面试官可能追问

哪些环节未来可以演进到更像 multi-agent，哪些环节即使并行了也仍然只是 model pipeline？

### 一个简短自测要点

必须同时说出三点：`感知专家`、`写作专家`、`当前不是严格 Multi-Agent / 不是 MoE`。

---

## 4. 题目

为什么 MemoLens 的 benchmark 要把 Mock 合同、公开外部调用、脱敏人工质量三种范围拆开，而不是做一个总分？

### 参考答案

因为这三类结果回答的是不同问题：

- Mock 合同证明 schema、引用、拒答、缓存和稳定快照。
- 公开外部调用证明真实 Provider 路径、token、缓存和延迟。
- 脱敏人工质量证明 grounding、claim support、citation correctness。

`docs/benchmark.md` 里明确写了三种 scope 不能混算。比如 Mock 50/50 通过不能推出真实视觉理解已经可靠；外部调用的 P50/P95 也不能和人工 grounding 支持率拼成一个总指标。当前只有一个外部模型，更不能拿它做跨模型排名。

### 结合 MemoLens 的理解

这其实和 Asset/Event/Diary 的分层思路一致，都是在防止“不同语义被粗暴揉成一个好看的数字”。面试里把这点讲清楚，会显得你不是只追漂亮指标，而是真的理解评测合同和证据边界。

### 面试官可能追问

如果招聘方只愿意听一个数字，你会怎样压缩表达而不误导？

### 一个简短自测要点

记住：`schema 正确 != 语义 grounded；外部延迟 != 质量排名。`

---

## 5. 题目

为什么当前版本仍然以 SQLite 为主，而不是在 `v0.1.0` 前强行切 PostgreSQL？

### 参考答案

因为 MemoLens 当前是单用户、本地优先、可复现优先的 MVP。SQLite 对这个阶段是阶段性最优：部署成本低、和本地 Docker/Mock Quick Start 兼容好、便于 clean checkout 复现。真正需要 PostgreSQL 的信号应该来自多人共享、远程部署、更高并发写入、后台任务规模化等真实需求，而不是“为了简历上更像大项目”。

同时，当前设计并没有把未来迁移堵死：

- `schema_migrations` 已经演进到 6 次迁移。
- 外键和关系表把证据链做成了可约束结构。
- `generation_jobs` 给未来异步任务和幂等任务留下了演进位置。

所以今天的准确说法是：SQLite 是当前已验收方案，PostgreSQL 是合理演进方向，但不是已经落地的能力。

### 结合 MemoLens 的理解

这一题要避免“SQLite 只是 demo 数据库”这种低质量回答。对于 MemoLens 这种强调本地复现、Mock CI、公开合成演示的项目，SQLite 反而更符合当前目标。真正还没解决的是 `OPEN-012` 逐条删除语义、`OPEN-006` 长耗时反馈、`OPEN-007` 训练型 embedding 验收这些问题。

### 面试官可能追问

如果真的迁 PostgreSQL，你最先验证的是性能，还是事务/外键/迁移兼容？为什么？

### 一个简短自测要点

标准表述：`SQLite 是当前阶段最优，不是因为不会迁 PostgreSQL。`

---

## 6. 题目

为什么 Day 18 要专门增加 `GET /api/v1/memory/events`，而不是让客户端拿 search 接口做空查询浏览？

### 参考答案

因为浏览和检索不是同一种语义。搜索接口表达的是“用户带着 query 查找相关记忆”，它有 query、FTS5、向量、RRF、过滤这些检索语义；而浏览接口表达的是“先看当前有哪些事实源”，它只需要按业务时间或创建时间稳定列出最近 Event，并保留 `source_ids`。

如果强行用空查询或伪造关键词做历史浏览，会把浏览语义和检索语义混在一起，还会污染排序和后续指标解释。所以 MemoLens 当前把浏览单独做成只读、有上限、无 query 依赖的接口，这是更清晰的产品和工程边界。

### 结合 MemoLens 的理解

这和项目里很多设计是一致的：Asset vs Event vs Diary 分层，事实层 vs 表达层分层，浏览 vs 搜索分层。MemoLens 宁愿多一个明确接口，也不愿靠“hack 一个空查询”维持表面简洁。

### 面试官可能追问

如果未来 Event 数量很多，你会如何在不破坏时间排序合同的前提下做分页？

### 一个简短自测要点

一句话：`浏览是事实源列表，搜索是检索行为，不能混。`

---

## 7. 题目

为什么 MemoLens 要把 Day 27 的 Mock CI、贡献治理和候选源码审计作为正式交付，而不是当成“和模型能力无关的杂事”？

### 参考答案

因为对一个要开源展示、拿去面试讲的项目来说，安全复现能力本身就是工程能力。Day 27 的交付解决的是：

- 别人能否在无 Key、无私有图片、无外部网络模型的前提下复现核心合同。
- 仓库是否会把真实 Provider、Docker 部署、私有素材误带进公开 CI。
- 贡献者是否知道哪些内容可以改、哪些边界不能越过。

所以 `.github/workflows/mock-ci.yml`、`CONTRIBUTING.md`、`SECURITY.md`、`LICENSE`、`check_day27_governance.py` 并不是附属品，而是在把“工程边界”从口头说明变成自动化合同。

### 结合 MemoLens 的理解

MemoLens 到 `v0.1.0` 的一个强点，就是没有把“本地跑过一次”伪装成“别人也能可信复现”。Day 27 和 Day 28 说明项目已经开始关注 deliverability、privacy boundary 和 governance，而不只是功能堆叠。

### 面试官可能追问

如果只能保留一个发布治理动作，你会留下 Mock CI、候选审计，还是隐私文档？为什么？

### 一个简短自测要点

记住：`可复现、安全、范围清晰，也是项目能力的一部分。`

---

## 8. 题目

Day 28 的 `v0.1.0` 发布为什么要强调“本地 annotated Git tag”，而不能对外说成“已经部署上线”？

### 参考答案

因为当前真实状态就是本地 Git 发布完成，而不是远端托管或生产部署完成。`docs/releases/v0.1.0.md` 和 `docs/reports/week-4-day-28.md` 都明确写了：

- 已完成的是本地 tag、最终公开合成回归、iOS Candidate Demo、README/release notes。
- 没完成也不能冒充完成的是远端推送、GitHub Release、线上部署、容量承诺、真实公网服务。

这种表述看起来保守，但它避免了把“本地可验证交付”偷换成“线上产品已上线”。对面试来说，这比模糊吹成部署完成更可信。

### 结合 MemoLens 的理解

这题最好顺带讲 `OPEN-012`、`OPEN-006`、`OPEN-007` 这些未关闭 P1。也就是说，项目已经到本地发布闭环，但还没有到多用户、可删除、可异步、真实语义检索 fully validated 的阶段。边界越讲清楚，可信度越高。

### 面试官可能追问

如果现在要往真实线上部署推进，你会先补哪一类能力：认证/数据删除，还是 PostgreSQL/队列/反向代理？

### 一个简短自测要点

一定要会说：`当前是本地发布标签，不是线上部署完成。`

---

## 9. 题目

MemoLens 当前还没有解决哪些重要 P1，面试里应该怎样诚实表述？

### 参考答案

至少要能说清四类未关闭边界：

- `OPEN-012`：没有逐条数据删除、保留期或多用户隔离。
- `OPEN-006`：真实 Event 抽取可能长时间无阶段反馈，还没有异步 job / SSE 进度。
- `OPEN-007`：默认向量后端还不是已验收的训练型多语言 embedding / FAISS。
- `OPEN-004/005/008`：视觉类别、跨图顺序和自然语言 claim 仍可能只有部分受证据支持。

正确讲法不是“这些都快做完了”，而是说明：

- 哪些已经通过当前版本规避。
- 哪些只是在日志中跟踪、还未进入已验收能力。
- 哪些是 v0.2 之前必须补的隐私或可靠性短板。

### 结合 MemoLens 的理解

这题实际上在考你会不会讲真实进度。MemoLens 的优点之一是 issue log 和 open questions 维护得比较诚实，所以你完全可以把“已实现、已验证、已缓解、仍待解决”分层说清楚，而不必编造一个“全都闭环”的故事。

### 面试官可能追问

如果只允许你下一步先关掉一个 P1，你会先选哪个？为什么它比其他项更值得优先做？

### 一个简短自测要点

不要背空话，至少能报出 `OPEN-012 / OPEN-006 / OPEN-007 / OPEN-008` 这几个编号和性质。

---

## 10. 题目

如果让你用 2 分钟总结 MemoLens 当前真实完成度，你应该怎么讲，才能既突出亮点又不把计划中的能力说成已完成？

### 参考答案

可以按“已完成主链路、已验证发布边界、未完成 P1”三段来讲：

第一段，已完成主链路：MemoLens 已经落地 `Asset -> Event -> Timeline -> Diary -> Memory Index -> Grounded Answer` 的证据链，后端和 iOS 主流程、Mock CI、公开合成回归、`v0.1.0` 本地发布都已经有仓库内证据。

第二段，核心亮点：最重要的不是“接了一个 VLM API”，而是把视觉事实、推测、顺序证据、段落引用、检索和 grounded answer 做成 typed contract。MiniCPM-V 是感知专家，DeepSeek 等文本模型是写作专家，`Event` 是二者之间的 evidence-carrying semantic IR。

第三段，诚实边界：当前还没有逐条删除、多用户隔离、异步长任务反馈、训练型 embedding/FAISS 的完整验收，也不能把本地发布标签说成线上部署完成。benchmark 也坚持把 Mock、外部调用和人工 grounding 分开陈述。

### 结合 MemoLens 的理解

这题本质上是在考“叙事压缩能力”。你不能只背功能清单，要把项目最核心的设计取舍、真实工程证据和未完成边界压缩成一个可信的 2 分钟版本。

### 面试官可能追问

如果继续追问 5 分钟，你会优先深挖三层模型、benchmark，还是发布治理？为什么？

### 一个简短自测要点

2 分钟结构固定成三段：`主链路`、`核心亮点`、`诚实边界`。
