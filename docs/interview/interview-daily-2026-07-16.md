# MemoLens 每日面试复习（2026-07-16）

## 1. 题目

为什么 `EventCreate.sequence_edges` 要和 `source_ids` 一起建模，而且还要校验“边必须引用本 Event 的素材、不能重复、不能成环”？

### 参考答案

因为 MemoLens 现在不只想表达“发生了什么”，还想在证据足够时表达“哪些素材之间存在可验证的先后关系”。所以 `backend/app/domain.py` 里的 `EventCreate` 新增了 `sequence_edges: list[EventSequenceEdge]`，每条边都要求 `before_source_id`、`after_source_id`、`basis`、`evidence`，并且通过 Pydantic 校验保证：

- 边两端必须是两个不同的 `source_id`。
- 只能引用当前 Event 自己的 `source_ids`。
- 同一对边不能重复。
- 整体必须是有向无环图，不能形成自相矛盾的顺序环。

这说明 MemoLens 没把“顺序”当成自由文本修辞，而是当成可验证的 typed semantic IR 一部分。否则如果只是让模型写一句“先倒奶再倒咖啡”，系统无法判断它到底有没有证据，也无法把顺序关系传递给 Timeline、Diary 和 Memory Answer。

### 结合 MemoLens 的理解

这题最能体现 Day 14 之后的真实演进：MemoLens 现在的 Event 已经不是只有 `visible_facts` / `uncertain_claims`，而是把顺序证据也纳入了结构化合同。与此同时，系统也很诚实地保留边界：如果模型拿不出足够证据，就不生成 `sequence_edges`，而不是为了叙事完整硬补一个“看起来合理”的步骤链。

### 面试官可能追问

如果未来一个 Event 里有 8 张图、很多局部动作，你会继续用 DAG 表达顺序，还是改成更强的状态机或 timeline segment？

### 一个简短自测要点

记住一句话：`sequence_edges` 不是润色字段，而是“顺序也要带证据”的结构化合同。

---

## 2. 题目

为什么 MemoLens 当前要把 `Diary v2` 和 `memory_answer_v2` 都做成“没有顺序证据就明确说不知道顺序”，而不是沿用常识补出一个看起来更完整的答案？

### 参考答案

因为一旦系统允许模型靠常识补顺序，下游用户看到的就不再是 grounded answer，而是“有引用外观的脑补”。MemoLens 当前修的正是这类问题：如果 `Event` 没有足够可靠的 `sequence_edges`，那 Diary 和 Memory Answer 就只能保留“看到了哪些动作”，同时明确顺序未知，而不能把“通常制作咖啡的流程”包装成“这次图里真实发生的顺序”。

这背后的原则是证据优先于叙事完整性。MemoLens 的目标不是让输出永远更像人写的文章，而是让每个关键 claim 都尽量回到素材证据和结构化 Event。顺序错误一旦写进日记或记忆问答，会沿着 `Asset -> Event -> Timeline -> Diary -> Memory Answer` 链一路传播，后果比一条保守拒答更糟。

### 结合 MemoLens 的理解

`docs/quality/project-issue-log.md` 和 `eval/README.md` 都反映了这个边界：Day 14 v7 完整回归已经把“伪顺序”作为重点修复对象，但对拿铁流程这种没有足够局部状态证据的 case，系统仍然保守标记为顺序未知。这正是 MemoLens 的工程诚实，而不是能力不够就回避问题。

### 面试官可能追问

如果用户体验团队觉得“顺序未知”太生硬，你会怎么改文案而不破坏 grounding 边界？

### 一个简短自测要点

回答里一定要出现：`宁可保守拒答，也不伪造带引用的顺序结论。`

---

## 3. 题目

为什么说 `Event` 仍然是 MemoLens 的“类型化、携带证据的语义中间表示与接口契约”，但当前系统依然不是严格的 Multi-Agent，也不是 MoE？

### 参考答案

因为 `Event` 的职责已经非常清楚：它把视觉模型看到的东西变成可校验、可持久化、可复用的 typed contract，再把这份合同交给 Diary 和 Memory Answer。MiniCPM-V 等视觉模型更像感知专家，DeepSeek 等文本模型更像写作专家，而 `Event` 正是两者之间的接口契约与 evidence-carrying IR。

但这不等于当前系统就是严格 Multi-Agent。MemoLens 现在的主链路还是数据依赖明显的顺序模型级联：

`Asset -> Event -> Timeline -> Diary -> Memory Index -> Grounded Answer`

下游阶段没有独立目标管理、自主规划、工具调用循环，也没有多个 agent 之间的自治协商。它更准确的说法是：

- Evidence-grounded Compound AI System
- Role-specialized Multi-model Orchestration
- Typed Semantic IR Heterogeneous Model Cascade

它也不是 MoE，因为 MoE 讨论的是单个神经网络内部的专家路由，而 MemoLens 这里是应用层对多个独立模型和确定性服务的编排。

### 结合 MemoLens 的理解

今天最容易讲清楚的变化，是 `Event` 的合同比前几天更强了：不仅有 `visible_facts`、`uncertain_claims`，还有 `sequence_edges`。这更能说明它是稳定接口契约，而不是一段模型自由文本。但“合同更强”不代表“系统已经进化成自治 agent 网络”，这两个概念必须分清。

### 面试官可能追问

如果以后把独立素材组抽取、质量审查、多版本写作并行起来，你会在什么点上认为它开始接近真正的多 Agent？

### 一个简短自测要点

30 秒内说清三句话：`Event 是 typed IR`、`当前是顺序级联`、`不是严格 Multi-Agent 也不是 MoE`。

---

## 4. 题目

MemoLens 当前哪些环节可以并行，哪些环节必须顺序执行？为什么“能并行一些支线”不等于“主链路已经天然并行”？

### 参考答案

必须顺序执行的，是存在强数据依赖的主链路。Diary 必须等 Event，Memory Index/Search/Answer 又必须建立在已经落库并可检索的 Event/Diary 上，所以核心链路天然是顺序模型级联。

可以并行的是相对独立的支线，比如：

- 不同素材组之间的 Event 抽取。
- 同一批已确定 Event 上的多版本写作。
- 离线质量评审与评测 case 运行。
- 一些不改动事实源的派生计算。

但只要下游要消费 `Event`，它就仍然受前一步的结构化结果约束。也就是说，MemoLens 当前的真实口径应该是“主链路顺序执行，局部支线可并行”，而不是为了显得高级就说成“所有阶段都在多 Agent 并发协作”。

### 结合 MemoLens 的理解

这题可以直接结合 `OPEN-006`。当前一个真实问题就是同步 Event 抽取可能接近百秒，无反馈等待很差，但这不代表第一反应就是把整个主链路乱并行。更合理的做法是先识别哪些阶段可以异步化、哪些阶段必须等 `Event` 这个 typed contract 出来再继续。

### 面试官可能追问

如果你明天优先优化体验而不是追求架构炫技，你会先做异步 job、SSE 进度，还是先做多阶段并行？为什么？

### 一个简短自测要点

不要只答“哪些能并行”；一定要补一句“为何 Event 依赖让主链路必须顺序”。

---

## 5. 题目

为什么 MemoLens 对“时间”这么谨慎，既要保留 `captured_at`，又要避免把 `created_at` 之类的存储元数据混进模型上下文？

### 参考答案

因为“拍摄时间”“业务时间”“数据库创建时间”是三件不同的事。MemoLens 已经真实踩过坑：如果把 Event 的 `created_at` 暴露给模型，它可能把数据库写入时间误当成用户经历发生时间；如果 iOS 侧图片规范化或后端 EXIF 解析不完整，又会导致真正的 `captured_at` 丢失，让 Timeline 只能显示 `unknown`。

所以当前系统同时做了两件事：

- 在 Asset 层尽量保留真实 `captured_at`，并修补 iOS 规范化与后端 nested EXIF 读取的链路。
- 在 Memory Answer 层剔除 `id/created_at/updated_at` 这类存储元数据，不让模型把它们当证据字段。

这说明 MemoLens 把时间当成 evidence boundary，而不是“数据库里有一个日期字段就够了”。

### 结合 MemoLens 的理解

这个问题横跨 Day 13 和 Day 17 的真实 issue：一边是 grounded answer 把存储元数据当证据，一边是 iOS 图片规范化差点把 EXIF 时间弄丢。两类问题表面不同，本质上都在提醒你，时间字段如果不区分来源，就会同时伤害 Timeline、Diary 和 Memory Answer 的可信性。

### 面试官可能追问

如果未来同时存在用户手动编辑时间、EXIF 时间和模型推断时间，你会如何定义优先级和冲突合同？

### 一个简短自测要点

牢记一句：`created_at 是存储时间，不是经历时间。`

---

## 6. 题目

Day 19/Day 14 这套评测为什么要坚持“22 条自动项 + 3 条人工 grounding 入口”分开保存，而不是把所有结果混成一个漂亮的总分？

### 参考答案

因为自动化合同通过率和真实语义 grounding 不是一回事。Mock 自动项能很好地证明 schema、引用关系、拒答合同、缓存/usage 和运行器稳定性，但它并不能证明真实模型对图片内容的理解就已经可靠。相反，人工 grounding / claim-to-citation 审核关心的是另一层问题：引用对不对、claim 有没有证据、有没有把推测写成事实。

如果把这两类指标混成一个数字，项目就会很容易过度宣传。MemoLens 现在的做法更工程化：

- 自动项单独统计 deterministic contract。
- 真实 Provider 的脱敏人工审核单独统计 supported / partial / unsupported。
- 明确哪些是历史失败归因、哪些是当前完整回归。

这样讲出来虽然没那么“好看”，但更可信，也更利于后续回归。

### 结合 MemoLens 的理解

今天这题最值得强调的，是项目没有把 Day 14 的 remaining partial case 藏起来，而是继续在 `OPEN-004/005/008` 下跟踪。这种把“结构通过”和“语义仍有边界”分开讲的习惯，本身就是面试里的加分项。

### 面试官可能追问

如果招聘方只想看一个总指标，你会怎么给出不误导的摘要版本？

### 一个简短自测要点

答题时一定要说：`schema pass != grounding pass`。

---

## 7. 题目

MemoLens 现在为什么仍然以 SQLite 为主，而不是直接迁到 PostgreSQL？`generation_jobs`、外键和 migration 在这个决策里分别起什么作用？

### 参考答案

因为当前阶段最重要的是单用户、本地优先、可复现和低运维复杂度。SQLite 足够支撑现在的 MVP，而且更适合 Docker 快速复现、Mock Quick Start 和本地评测。真正逼迫迁移 PostgreSQL 的信号，应该是多人共享、远程部署、更高并发写入或更严格的后台任务调度，而不是“为了看起来更像正式项目”。

但 MemoLens 也不是完全没为演进做准备：

- migration 让 schema 可以逐步演进，而不是一次性重建数据库。
- 外键和关系表保证证据链是可约束的，不是随意 JSON 拼接。
- `generation_jobs` 让异步任务、幂等键和状态迁移有了清晰的演进落点。

这代表当前设计是“先用 SQLite 做事实源和合同验证，把未来迁移的结构债提前还掉一部分”，而不是把 PostgreSQL 神化成今天必须立刻完成的里程碑。

### 结合 MemoLens 的理解

这题最好顺带提 `OPEN-011` 和 `OPEN-012`。今天真正阻塞开源/发布的，不是数据库名气不够，而是安全 Git 基线、逐条删除语义、公开边界这些更贴近项目真实阶段的问题。

### 面试官可能追问

如果你真的迁 PostgreSQL，第一个最担心的不是 SQL 语法差异，而是什么工程问题？

### 一个简短自测要点

边界表述要准确：`当前是结构上为迁移做准备，但 PostgreSQL 还不是已验收能力。`

---

## 8. 题目

为什么 Day 18 要专门补一个 `GET /api/v1/memory/events` 浏览接口，而不是强行让客户端拿 search 接口做“空查询历史浏览”？

### 参考答案

因为“浏览”与“检索”是两种不同语义。search 需要非空 query，本来就应该表达“用户带着一个问题去找相关记忆”；如果为了让 iOS 记忆页能展示最近历史，就硬塞一个固定关键词或通配符，不仅会污染排序逻辑，也会把“事实源浏览”和“派生检索召回”混为一谈。

所以 MemoLens 新增了只读、有上限、按业务时间或创建时间倒序的 `GET /api/v1/memory/events`。这样客户端可以稳定展示最近 Event 与来源，而搜索仍然保留自己的 query、向量、RRF 和过滤逻辑。

### 结合 MemoLens 的理解

这题很适合讲“不要为了省一个接口，把两个不同语义硬拼在一起”。MemoLens 的很多设计其实都在做这种分层：Asset vs Event vs Diary，浏览 vs 搜索，结构合同 vs 语义质量。它们看起来让系统更复杂一点，但长期更清楚、更可测。

### 面试官可能追问

如果以后 Event 很多，这个 browse 接口会怎么分页，才不会破坏当前“时间排序 + 来源引用”的合同？

### 一个简短自测要点

记住一句：`空查询浏览不是检索，只是事实源列表。`

---

## 9. 题目

Day 20/21 为什么要花精力做 Mock Quick Start、公开 demo assets、隐私边界审计和候选门禁，而不是把这些都视为“和模型能力无关的杂活”？

### 参考答案

因为对一个要拿去面试和开源展示的项目来说，“别人能不能复现、会不会误触真实 Provider、会不会泄露私有图片或 Key”本身就是工程能力的一部分。MemoLens 的 Day 20/21 不是在堆附加功能，而是在把项目从“本机上能跑”推进到“别人能安全复现、你也能诚实演示”。

这包括几件很具体的事：

- Mock Quick Start 强制覆盖 `.env` 中的真实 Provider 配置，避免误调用外部模型。
- 公开 demo assets 使用可重建合成图和 manifest，而不是拿私有照片糊弄演示。
- 隐私文档如实说明当前没有逐条删除 API、没有认证、没有原图下载路由。
- 候选门禁把大文件、私有图片、raw retry artifact 和疑似凭据拦在首个 commit 之外。

这些事情和“模型推理多强”不是同一维度，但它们决定了项目能不能作为一个可信的工程作品被拿出去讲。

### 结合 MemoLens 的理解

今天项目最容易被面试官认可的一点，就是没有把 Mock 演示伪装成真实模型质量，也没有把未完成的删除、认证、PhotosPicker 候选复验写成“已全部闭环”。这种边界感比多接几个模型 API 更有说服力。

### 面试官可能追问

如果只能保留一个你认为最体现工程成熟度的发布动作，你会选 Quick Start、隐私边界文档，还是候选审计？为什么？

### 一个简短自测要点

不要把这些说成杂活，要把它们说成 `reproducibility + safety + honest delivery`。

---

## 10. 题目

如果你现在用 2 分钟总结 MemoLens 的真实完成度，怎样既讲出亮点，又不把 Day 21 尚未收口的边界说成“已经完成”？

### 参考答案

我会先说，MemoLens 当前已经形成一条可运行的多模态记忆主链路：

`Asset -> Event -> Timeline -> Diary -> Memory Index -> Grounded Answer`

其中核心亮点不是“接了很多模型”，而是把 `Event` 设计成类型化、携带证据的语义中间表示，让感知模型和写作模型通过显式合同协作，并把幻觉控制、证据追踪、风格复用、检索和 grounded answer 串在同一套数据模型上。

然后我会讲真实已完成边界：当前后端主链路、Day 19 评测合同、Mock Quick Start、公开 demo assets、隐私说明和大部分 iOS/live integration 证据都已到位，本地 `backend/tests` 当前通过，`ruff check backend eval` 也通过。

最后我会明确未完成边界：Day 21 仍有系统 PhotosPicker 候选复验和首次安全 Git baseline 待完成；`OPEN-004/005/008` 的 grounding / claim-to-citation 质量仍在持续跟踪；逐条删除、认证、训练型 embedding、长调用异步反馈等属于后续演进，不应夸成已完成。

### 结合 MemoLens 的理解

这题的关键不是“会不会总结”，而是能不能同时守住三层边界：已实现、已验证但仍有局部风险、计划中。MemoLens 现在最有价值的表达方式，就是敢把剩余问题和未完成点直接说出来。

### 面试官可能追问

如果面试官继续追问“那你最想在下周补哪一项”，你会优先选 PhotosPicker 候选复验、Git baseline，还是逐条删除能力？为什么？

### 一个简短自测要点

2 分钟总结必须同时出现：`核心亮点`、`当前已验证主链路`、`明确未完成边界`。
