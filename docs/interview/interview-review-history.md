# MemoLens 面试复习历史

用于记录每日题目标题、主题和 Asset/Event/Diary 复习角度，支持间隔复习与避免连续两天同角度重复。

## 2026-07-12

1. `为什么说 Event 是类型化、携带证据的语义中间表示，但当前系统还不是严格 Multi-Agent？`
主题：Asset/Event/Diary 核心亮点
复习角度：架构术语与边界；Typed Semantic IR；感知专家/写作专家；非严格 Multi-Agent；非 MoE

2. `EventCreate 的字段和校验为什么要把 visible_facts 与 uncertain_claims 强行分开？`
主题：Asset/Event/Diary 核心亮点
复习角度：Pydantic 代码格式、字段约束；为什么事实与推测分离；grounding 边界

3. `为什么 Event 和 Asset 要做多对多，Diary 段落又要同时引用 Event 和 Asset，还要保存 position？`
主题：Asset/Event/Diary 核心亮点
复习角度：Event-Asset 多对多；段落双引用；为什么保存 position

4. `当前为什么先用 SQLite，而不是一开始就上 PostgreSQL？`
主题：数据库与演进
复习角度：SQLite 与 PostgreSQL 取舍；migration；外键；幂等任务

5. `POST /api/v1/events/extract 当前到底实现到了哪一步？`
主题：事件抽取实现
复习角度：真实代码边界；证据不足；一次修复；真实 Provider 末验收

6. `MemoLens 的缓存、usage 和成本控制目前是怎么实现的？`
主题：成本与可观测性
复习角度：风格重写缓存的规划收益；成本记录；usage；证据链下游收益

7. `目前 Asset 层有哪些真实工程价值？`
主题：素材层工程设计
复习角度：Asset 身份、去重、EXIF 时间、处理状态、数据库边界

8. `当前 Provider 层的结构化重试和稳定错误映射解决了什么真实问题？`
主题：模型网关可靠性
复习角度：结构化输出合同；错误码；安全错误映射；真实问题闭环

9. `如果面试官追问哪些环节可以并行，哪些环节必须顺序执行，你应该怎么回答？`
主题：系统架构取舍
复习角度：顺序模型级联；并行支线；数据依赖；能力专门化

10. `站在今天这版代码上，MemoLens 还有哪些重要风险和下一步？`
主题：项目边界与路线
复习角度：开放问题；未实现能力；真实进度表达

## 2026-07-14

1. `为什么说 Event 在 MemoLens 里不仅是数据结构，更是模型间的类型化、携带证据的语义中间表示与接口契约？`
主题：Asset/Event/Diary 核心亮点
复习角度：架构术语与边界；Typed Semantic IR；感知专家/写作专家；非严格 Multi-Agent；非 MoE

2. `MemoLens 为什么不直接从图片生成日记，而要坚持 Asset -> Event -> Diary 三层分离？`
主题：Asset/Event/Diary 核心亮点
复习角度：为什么不直接图片到日记；为什么事实与推测分离；证据追踪与下游收益

3. `为什么要让 event_assets、diary_paragraph_events、diary_paragraph_assets 保留 position 或段落级引用，而不是简单存 JSON 数组？`
主题：Asset/Event/Diary 核心亮点
复习角度：Event-Asset 多对多；段落双引用；为什么保存 position

4. `event_extraction_v5 的 direct_event -> grounded_fallback 级联，到底解决了什么真实工程问题？`
主题：事件抽取实现
复习角度：Heterogeneous Model Cascade；grounded fallback；真实工程边界；OPEN-005

5. `如果面试官追问哪些环节可以并行，哪些环节必须顺序执行，你应该如何基于 MemoLens 当前代码回答？`
主题：系统架构取舍
复习角度：顺序模型级联；并行支线；数据依赖；能力专门化

6. `MemoLens 当前为什么仍以 SQLite 为主，而不是直接切 PostgreSQL？`
主题：数据库与演进
复习角度：SQLite 与 PostgreSQL 取舍；migration；派生索引；演进边界

7. `为什么说 confidence 不能被当成真实概率，以及 MemoLens 当前对 confidence 的处理暴露了哪些边界？`
主题：评测与可信性
复习角度：confidence 校准；OPEN-004；OPEN-008；质量信号 vs 概率

8. `Day 13 的 POST /api/v1/memory/answer 为什么要把 Event 的 id/created_at/updated_at 从模型上下文里剔除？`
主题：RAG 与 grounded answer
复习角度：metadata leakage；证据边界；claim-to-citation；OPEN-008

9. `MemoLens 最近新增的 QA 修复为什么只在缺失 confidence 时做保守默认，而不去本地猜测 citation 或 evidence？`
主题：模型网关可靠性
复习角度：结构兼容边界；代码不创造证据；2026-07-13 QA 修复

10. `如果让你用 2 分钟总结 MemoLens 当前真实进度、亮点和未完成边界，你会怎么讲？`
主题：项目边界与路线
复习角度：2 分钟项目深挖；真实完成 vs 评测中 vs 计划中

## 2026-07-16

1. `为什么 EventCreate.sequence_edges 要和 source_ids 一起建模，而且还要校验“边必须引用本 Event 的素材、不能重复、不能成环”？`
主题：Asset/Event/Diary 核心亮点
复习角度：Pydantic 代码格式、字段约束和数据库关系；顺序证据边；Typed Semantic IR 新增边界

2. `为什么 MemoLens 当前要把 Diary v2 和 memory_answer_v2 都做成“没有顺序证据就明确说不知道顺序”，而不是沿用常识补出一个看起来更完整的答案？`
主题：Asset/Event/Diary 核心亮点
复习角度：反例与边界；sequence_edges 不能解决什么；幻觉控制；证据优先于叙事完整

3. `为什么说 Event 仍然是 MemoLens 的“类型化、携带证据的语义中间表示与接口契约”，但当前系统依然不是严格的 Multi-Agent，也不是 MoE？`
主题：Asset/Event/Diary 核心亮点
复习角度：架构术语与边界；Evidence-grounded Compound AI System；Role-specialized Multi-model Orchestration；非严格 Multi-Agent；非 MoE

4. `MemoLens 当前哪些环节可以并行，哪些环节必须顺序执行？为什么“能并行一些支线”不等于“主链路已经天然并行”？`
主题：系统架构取舍
复习角度：顺序模型级联；可并行支线；Event 依赖；长调用与异步反馈

5. `为什么 MemoLens 对“时间”这么谨慎，既要保留 captured_at，又要避免把 created_at 之类的存储元数据混进模型上下文？`
主题：时间建模与证据边界
复习角度：业务时间 vs 存储时间；EXIF；metadata leakage；Timeline/Memory Answer 可信性

6. `Day 19/Day 14 这套评测为什么要坚持“22 条自动项 + 3 条人工 grounding 入口”分开保存，而不是把所有结果混成一个漂亮的总分？`
主题：评测与可信性
复习角度：自动合同 vs 语义 grounding；claim-to-citation；真实边界表达

7. `MemoLens 现在为什么仍然以 SQLite 为主，而不是直接迁到 PostgreSQL？generation_jobs、外键和 migration 在这个决策里分别起什么作用？`
主题：数据库与演进
复习角度：SQLite 与 PostgreSQL 取舍；migration；幂等任务；阶段性最优

8. `为什么 Day 18 要专门补一个 GET /api/v1/memory/events 浏览接口，而不是强行让客户端拿 search 接口做“空查询历史浏览”？`
主题：记忆检索与产品语义
复习角度：浏览 vs 检索；事实源列表；接口语义分离

9. `Day 20/21 为什么要花精力做 Mock Quick Start、公开 demo assets、隐私边界审计和候选门禁，而不是把这些都视为“和模型能力无关的杂活”？`
主题：发布与工程成熟度
复习角度：reproducibility；privacy boundary；safe delivery；honest demo

10. `如果你现在用 2 分钟总结 MemoLens 的真实完成度，怎样既讲出亮点，又不把 Day 21 尚未收口的边界说成“已经完成”？`
主题：项目边界与路线
复习角度：2 分钟项目深挖；真实已验证主链路；剩余门禁与开放问题

## 2026-07-17

1. `如果面试官让你“贴着代码讲清楚 Asset / Event / Diary 三层模型”，你应该如何结合 AssetResponse、EventCreate、DiaryCreate 和关系表来回答？`
主题：Asset/Event/Diary 核心亮点
复习角度：Pydantic 代码格式、字段约束和数据库关系；关系表与 position；typed contract

2. `为什么 MemoLens 到 v0.1.0 仍坚持“不直接图片到日记”，而是把 visible_facts 和 uncertain_claims 强行拆开？`
主题：Asset/Event/Diary 核心亮点
复习角度：为什么不直接图片到日记；为什么事实与推测分离；RAG 与评测下游收益

3. `如果你要用 30 秒解释 MemoLens 的核心亮点，同时区分它和严格 Multi-Agent、MoE 的区别，你会怎么说？`
主题：Asset/Event/Diary 核心亮点
复习角度：30 秒电梯表达；架构术语与边界；感知专家/写作专家；非严格 Multi-Agent；非 MoE

4. `为什么 MemoLens 的 benchmark 要把 Mock 合同、公开外部调用、脱敏人工质量三种范围拆开，而不是做一个总分？`
主题：评测与可信性
复习角度：scope separation；schema vs grounding；真实边界表达

5. `为什么当前版本仍然以 SQLite 为主，而不是在 v0.1.0 前强行切 PostgreSQL？`
主题：数据库与演进
复习角度：SQLite 与 PostgreSQL 取舍；generation_jobs；migration；阶段性最优

6. `为什么 Day 18 要专门增加 GET /api/v1/memory/events，而不是让客户端拿 search 接口做空查询浏览？`
主题：记忆检索与产品语义
复习角度：浏览 vs 检索；接口语义分离；事实源列表

7. `为什么 MemoLens 要把 Day 27 的 Mock CI、贡献治理和候选源码审计作为正式交付，而不是当成“和模型能力无关的杂事”？`
主题：发布与工程成熟度
复习角度：Mock CI；governance；safe delivery；reproducibility

8. `Day 28 的 v0.1.0 发布为什么要强调“本地 annotated Git tag”，而不能对外说成“已经部署上线”？`
主题：项目边界与路线
复习角度：本地发布 vs 线上部署；真实口径；发布边界

9. `MemoLens 当前还没有解决哪些重要 P1，面试里应该怎样诚实表述？`
主题：项目边界与路线
复习角度：开放问题；已实现 vs 已缓解 vs 未解决；真实进度表达

10. `如果让你用 2 分钟总结 MemoLens 当前真实完成度，你应该怎么讲，才能既突出亮点又不把计划中的能力说成已完成？`
主题：项目边界与路线
复习角度：2 分钟项目深挖；主链路；核心亮点；诚实边界
