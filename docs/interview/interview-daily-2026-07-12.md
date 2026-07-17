# MemoLens 每日面试复习题（2026-07-12）

项目当前依据：`README.md`、`项目规划.md`、`项目具体执行规划.md`、`docs/interview/interview-highlights-asset-event-diary.md`、`docs/architecture/domain-models.md`、`docs/features/event-extraction.md`、`docs/quality/project-issue-log.md`、`docs/quality/open-questions.md`，以及当前后端代码与测试。

当前真实进度提醒：

- 已实现：Asset 上传与预处理、单图/多图 QA、Mock/OpenAI-compatible Provider、缓存与 usage、Asset/Event/Diary 领域模型、`POST /api/v1/events/extract`、Event 持久化、错误映射、Docker 与 47 项 pytest。
- 未完成或未最终验收：Event 去重与时间线排序、Diary 生成主链路、历史记忆 RAG、iOS 主流程、真实 MiniCPM-V 四图 Event 抽取最终验收。

---

## 1. 为什么说 Event 是 MemoLens 的“类型化、携带证据的语义中间表示”，但当前系统还不是严格 Multi-Agent？

参考答案：
MemoLens 当前更准确的说法是“基于类型化语义中间表示的异构模型级联”。`EventCreate` 在 `backend/app/domain.py` 里把视觉阶段输出固定成 `start_time/end_time/source_ids/place_text/people/activity/visible_facts/uncertain_claims/tags/confidence` 这些字段，所以上游视觉模型和下游写作模型之间不是靠自然语言松散传话，而是靠明确 schema 交接。`docs/interview/interview-highlights-asset-event-diary.md` 也明确区分了三件事：它借鉴了“专用 Agent”的能力专门化和显式契约，但当前主链路仍是有数据依赖的顺序级联，不是具有自主规划、工具循环和协商机制的严格 Multi-Agent；它更不是神经网络内部路由专家的 MoE。

结合 MemoLens 的理解：
这里最关键的面试表达是：MiniCPM-V 这类视觉模型是感知专家，未来 DeepSeek 一类文本模型更像写作专家，而 `Event` 是二者之间的接口契约。现在代码里真正落地的是“感知专家 + Typed Semantic IR + FastAPI 编排器”，还没有落地“自主 Agent 讨论后再决定计划”的系统。

面试官可能追问：
如果以后把日记写作、质量评审、多版本改写拆成多个独立 Agent，这个说法会怎么升级？

自测要点：
能一口气讲清“专用 Agent 类比成立在哪里、不成立在哪里、为什么不是 MoE”。

## 2. `EventCreate` 的字段和校验为什么要把 `visible_facts` 与 `uncertain_claims` 强行分开？

参考答案：
`EventCreate` 在 `backend/app/domain.py` 里要求 `visible_facts` 至少一条、`confidence` 在 0 到 1 之间、`source_ids` 非空且唯一，并且在 `validate_time_range` 中禁止 `visible_facts` 与 `uncertain_claims` 重叠。这样做是因为项目已经遇到过真实 grounding 问题：`docs/quality/project-issue-log.md` 记录了模型看到键盘后继续推断“正在学习或工作”的案例。把事实与推测拆开后，系统至少能把“桌面上有键盘”与“可能在学习”区分保存，不会把后者直接当事实写进中间层。

结合 MemoLens 的理解：
这不是“字段设计更优雅”这么简单，而是直接对应已发现的故障。当前真实代码只在 Event 抽取链路里完成了这种分离，`/api/v1/qa` 仍然还是 `VisualAnswer` 结构，所以回答时必须诚实说明“事件抽取已经缓解，问答主链路还未全面升级到同样 schema”。

面试官可能追问：
`confidence` 能不能直接当概率用？如果不行，你准备怎么校准？

自测要点：
能把字段设计和 `ISSUE-20260711-003` 的真实故障联系起来，不空谈“降低幻觉”。

## 3. 为什么 Event 和 Asset 要做多对多，Diary 段落又要同时引用 Event 和 Asset，还要保存 `position`？

参考答案：
`docs/architecture/domain-models.md` 和 `docs/interview/interview-highlights-asset-event-diary.md` 把这个关系讲得很清楚：一组图片可能共同支持一个 Event，一张图片也可能支持多个 Event，所以 Event-Asset 必须是多对多；未来 Diary 段落一段话可能综合多个 Event，也要回看多张原图，所以段落对 Event、Asset 也都是多对多。保存 `position` 是因为数据库关系天然无序，但素材输入顺序、段落顺序和引用顺序在时间线展示、证据回看、模型复现时都有意义。当前代码已经在 Day 9 里实现“按输入顺序传递 `position/asset_id/captured_at`”，测试也验证了 `event_assets.position` 与原输入顺序一致。

结合 MemoLens 的理解：
这是 MemoLens 未来能做证据追踪 UI 的基础。如果只保存一篇日记正文和一串图片 ID，后面就没法准确回答“这一段话到底是根据哪个事件、哪张图写的”。虽然 Diary 生成主链路还没实现，但段落级双引用已经在 schema 和表关系层面设计好了。

面试官可能追问：
如果一个 Event 抽错了，后面一篇 Diary 里引用它的多个段落会受什么影响？你怎么做局部修复？

自测要点：
不要只背“多对多更灵活”，要能讲出 UI 回溯、复现和局部修复为什么依赖 `position`。

## 4. 当前为什么先用 SQLite，而不是一开始就上 PostgreSQL？如果后续迁移，代码里哪些设计已经在为迁移铺路？

参考答案：
当前 README、`docs/architecture/domain-models.md` 和 `项目规划.md` 的口径一致：MemoLens 现在是单用户、本地优先的 MVP，SQLite 的优势是零额外服务、Docker 复现简单、开发速度快。真实代码里也能看到这个取舍：`schema_migrations` 记录版本，migration v1 是原地增量升级而不是推倒重建；`generation_jobs` 通过 `idempotency_key` 限制重复任务；外键和关系表已经把领域约束显式化了。这些都让未来迁移 PostgreSQL 更可控，因为业务约束不是散落在代码里的隐式假设。

结合 MemoLens 的理解：
这里回答时要强调“现在不用 PostgreSQL 是因为范围控制，不是因为不会设计可迁移系统”。已经落地的是 migration 和显式关系；还没落地的是真正的 PostgreSQL 迁移脚本、并发任务队列和多实例部署。

面试官可能追问：
如果未来把 Event 抽取做成异步任务，多实例并发下 SQLite 最先暴露什么问题？

自测要点：
能区分“当前合理取舍”和“未来演进方向”，不要把 PostgreSQL 说成已经接入。

## 5. `POST /api/v1/events/extract` 当前到底实现到了哪一步？边界条件和可信边界是什么？

参考答案：
根据 `docs/features/event-extraction.md`、`backend/app/services/events.py` 和 `backend/tests/test_event_extraction.py`，当前真实实现是：接口只接收 3 到 8 个不重复、已上传的 `asset_id`；服务会按请求顺序读取处理后的图片，附上 `position/asset_id/captured_at` 传给模型；模型返回后先过 `EventExtractionOutput` 的 Pydantic 校验，再做输入集合内引用校验；非法 JSON 或非法引用最多修复一次；证据不足时允许 `events=[]` 且 `insufficient_evidence=true`；合法 Event 才会持久化到数据库。当前自动化测试通过了，但真实 MiniCPM-V 四图 Event 抽取最终验收仍待确认，所以不能对外说“真实 Provider 的 Event 抽取已经完全验收通过”。

结合 MemoLens 的理解：
这题非常适合用来体现“我知道代码写到哪里，也知道还没验收到哪里”。很多面试官喜欢抓“你到底做完没有”，这里要主动把自动化验收完成和真实 Provider 末验收分开。

面试官可能追问：
为什么 2 图不让抽、9 图也不让抽？这个范围是产品约束还是模型/成本约束？

自测要点：
能清楚说出“3～8 个素材、一次修复、证据不足可空结果、真实 Provider 末验收”四个边界。

## 6. MemoLens 的缓存、usage 和成本控制目前是怎么实现的？这和 Asset → Event → Diary 分层有什么关系？

参考答案：
当前已实现的是 QA 链路的请求缓存和 usage 记录。`backend/app/services/qa.py` 里缓存键包含 `provider/model/prompt_version/question/asset_hashes/max_output_tokens`，命中后直接返回 `cached=true`、`latency_ms=0`；`model_calls` 记录素材数、token、延迟、缓存命中、费用、状态和错误码。`docs/reports/week-1-report.md` 还给出了费用计算和结构修复重试 token 累加的验收。Asset → Event → Diary 分层与此相关的关键点是：项目规划里已经明确希望“视觉分析结果保存为 Event，改写写作风格时不重复调用视觉模型”。这部分“复用 Event 降低后续写作成本”是设计目标，但 Diary 生成主链路还没有完成，不能表述成已实现。

结合 MemoLens 的理解：
回答时最好把“已实现”和“计划收益”拆开。已实现的是 QA 缓存与 usage；正在铺路的是 Event 作为可复用中间层，让后面风格改写不必再跑视觉模型。

面试官可能追问：
如果 Event 抽取未来也加缓存，缓存键至少要包含哪些字段，为什么？

自测要点：
不要把“规划中通过 Event 复用降低成本”说成“现在 Diary 改写已经走缓存”。

## 7. 目前 Asset 层有哪些真实工程价值？为什么 `AssetResponse` 里要有 `sha256`、`captured_at`、`processing_status` 和 `failure_code`？

参考答案：
`backend/app/schemas.py` 里的 `AssetResponse` 对应的不是简单上传结果，而是后续所有链路的证据基础。`sha256` 用于内容去重和缓存键；`captured_at` 来自 EXIF，为以后时间线排序和历史过滤提供依据；`processing_status/failure_code` 把媒体处理从“要么成功要么抛异常”改成了可观测状态；代码与文档也都强调不把图片二进制存进 SQLite，只存路径和元数据，避免数据库膨胀。第一周还专门修正了一个边界问题：HEIC 目前没有虚假声明为已支持。

结合 MemoLens 的理解：
Asset 层看起来像传统工程细节，但它直接决定后面 Event 是否可追踪、缓存是否稳定、时间线是否可信。没有稳定 Asset 身份，后面所有“证据链”都站不住。

面试官可能追问：
如果容器路径变化了，为什么业务仍然不该直接暴露文件路径给上游和模型？

自测要点：
能把 `sha256`、EXIF 时间、状态码和“数据库不存二进制”一次性串起来。

## 8. 当前 Provider 层的结构化重试和稳定错误映射解决了什么真实问题？

参考答案：
第一周已经碰到两个典型问题。其一，官方 MiniCPM-V API 曾返回字符串数组形式的 `citations`，不符合本地对象数组 schema；当前 `OpenAICompatibleClient` 会在校验失败时把原始输出带回修复对话，要求模型完整重写一次，而不是本地猜测修补。其二，`docs/quality/project-issue-log.md` 记录了过去“所有模型错误都被包成一个 502”的问题；现在通过 `AppError` 和集中映射，把超时、连接失败、鉴权失败、限流、非法结构、非法引用拆成稳定 `code/message/retryable`。测试已经覆盖这些分支。

结合 MemoLens 的理解：
这题能体现你不是只会“调 API”，而是在做可靠的模型网关。结构化重试解决的是模型输出不守合同，错误映射解决的是客户端和日志无法区分失败类型。

面试官可能追问：
为什么不在本地把错误的 `citations` 字符串直接猜测拆成对象，而一定要让模型重写？

自测要点：
说清“重试是为结构化合同服务，错误映射是为客户端行为和可观测性服务”。

## 9. 如果面试官追问“哪些环节可以并行，哪些环节必须顺序执行”，你应该怎么结合当前代码回答？

参考答案：
当前主链路里，真正必须顺序的部分是 Asset -> Event -> Diary，因为 Diary 的写作输入依赖 Event 这个中间表示，不能在 Event 还没确定前就写正文。`docs/interview/interview-highlights-asset-event-diary.md` 也明确说了当前系统是顺序级联。但有些工作未来可以并行：不同素材组之间的 Event 抽取、多版本写作、独立质量评审、甚至同一事件的多模型复核都可以做成并行支线。当前真实代码已经为这种演进做了部分准备，比如 `generation_jobs` 的任务状态机和 `idempotency_key`，但真正的异步任务编排、多 Worker 并发执行还没实现。

结合 MemoLens 的理解：
这是区分“架构概念理解”和“当前实现现状”的好题。答得好的关键不是一味追求并行，而是能识别数据依赖链。

面试官可能追问：
如果未来把 Event 抽取拆成多个并行分组，最后合并时最难的是一致性、排序还是去重？

自测要点：
先讲主链路依赖，再讲可并行支线，不要反过来说成“整个系统天然并行”。

## 10. 站在今天这版代码上，MemoLens 还有哪些重要风险和下一步？哪些已经是开放问题，哪些只是规划阶段？

参考答案：
从 `docs/quality/open-questions.md` 和 `项目具体执行规划.md` 看，当前最现实的三个风险是：第一，视觉事实与场景推测分离仍在进行中，下一步要完成真实 MiniCPM-V 四图 Event 抽取并纳入 grounding 回归集；第二，iOS 常见的 HEIC 上传兼容还没解决，真实移动端主链路会受影响；第三，Diary 生成、历史记忆 RAG、视频、图像向量检索都还没有进入“已实现”状态。也就是说，现阶段 MemoLens 的亮点更偏后端多模态理解、可靠中间表示和证据追踪，而不是完整产品已经全部交付。

结合 MemoLens 的理解：
这题本质上训练你在面试里“诚实但不失分”。你要把已完成的后端闭环讲实，把未完成的 Day 10+ 能力讲成明确路线，而不是假装已经有一整套智能日记产品。

面试官可能追问：
如果只能优先补一个风险，你会先做真实 Provider 的 Event 验收、HEIC，还是 Diary 生成？为什么？

自测要点：
能明确说出“真实 Event 抽取末验收、HEIC、Diary/RAG 未完成”这几个当下边界。
