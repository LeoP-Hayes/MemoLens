# 项目核心亮点：Asset → Event → Diary 三层记忆模型

> 面试定位：MemoLens 最核心的领域建模与 grounded generation 设计。
> 复习目标：不仅记住字段，还能解释为什么分层、怎样降低幻觉、如何追踪证据，以及替代方案的不足。

## 1. 一句话版本

MemoLens 不让多模态模型直接从图片生成日记，而是先把原始素材 `Asset` 转换为区分事实与推测、保留来源的结构化 `Event`，再由 `Event` 生成段落级可回溯的 `Diary`，从数据模型层面建立证据链和幻觉控制边界。

```text
Asset（原始证据）
  -> Event（结构化视觉事实）
  -> Diary（面向用户的自然语言表达）
```

## 1.1 专业架构命名与“专用 Agent”类比

这套设计与多 Agent 系统中的“专用 Agent”共享同一个核心思想：**按能力分工，并通过明确契约协作**。但就 MemoLens 当前实现而言，更准确的主称呼是：

> **基于类型化语义中间表示的异构模型级联**
> Typed-Semantic-IR Heterogeneous Model Cascade

从完整 AI 系统角度，也可以称为：

- **有证据约束的复合 AI 系统**（Evidence-grounded Compound AI System）。
- **角色专门化的多模型编排**（Role-specialized Multi-model Orchestration）。
- **感知—语义—表达分层架构**（Perception–Semantic–Presentation Architecture）。

各组件的专业角色可以这样映射：

| MemoLens 组件 | 专用角色 | 系统职责 |
| --- | --- | --- |
| MiniCPM-V 等视觉模型 | 感知专家（Perception Specialist） | 从图片中抽取可见事实、推测和证据引用 |
| `Event` | 类型化、携带证据的语义中间表示（Typed and Evidence-carrying Semantic IR） | 作为上下游的接口契约和可信边界 |
| DeepSeek 等文本模型 | 写作专家（Writing Specialist） | 只依据 Event 和用户补充组织自然语言 |
| FastAPI 服务与任务状态机 | 编排器（Orchestrator） | 校验输入输出、控制流程、重试和错误映射 |
| Asset 与关联表 | 证据存储（Evidence Store） | 保存原始证据、顺序和可追溯关系 |

它与“专用 Agent”方法相似的地方：

1. **能力专门化**：视觉理解和文本写作分别交给最合适的模型。
2. **显式协作契约**：不是靠自然语言随意传话，而是通过可校验的 `Event` schema 交接。
3. **独立替换与评测**：可单独更换感知模型或写作模型，并分别测抽取质量与写作质量。
4. **故障隔离**：能够判断错误发生在视觉抽取、结构化校验还是写作阶段。

需要诚实说明边界：当前 MemoLens **不是严格意义上的多 Agent 系统**。现阶段各阶段没有独立目标、规划、工具调用和自主循环，而且 `Diary` 依赖 `Event`，主链路是顺序级联而非并行协作。未来可以把独立素材组的 Event 抽取、质量评审和多版本写作并行化，但这不会改变主链路的数据依赖。

它也不是 **Mixture of Experts（MoE）**：MoE 通常指单个神经网络内部由路由器选择专家子网络；MemoLens 是应用层对多个独立模型和确定性服务的编排。

面试中推荐这样概括：

> MemoLens 是一个有证据约束的复合 AI 系统，通过角色专门化的异构模型编排，把 MiniCPM-V 作为感知专家，把 DeepSeek 等文本模型作为写作专家，并以 Event 这一类型化、携带证据的语义中间表示作为二者的接口契约。

真实模型测试进一步验证了“模型负责感知、代码负责合同”的必要性：MiniCPM-V 能识别咖啡设备和动作，但直接生成复杂 Event JSON 时会出现字段、引用和拒答波动。v5 因此采用 graceful degradation：先尝试直接 Event；失败时让模型只返回简单的 Grounded VisualAnswer，再由确定性 Adapter 把 citations/evidence/uncertainty 转成严格 Event。Adapter 不创造视觉事实，API 通过 `extraction_strategy` 暴露实际路径，整个请求最多两次模型调用。

## 2. 为什么不能直接“图片 → 日记”

直接生成虽然代码少，但有五个问题：

1. 模型容易把常识推测写成真实经历。
2. 用户切换写作风格时需要重新调用视觉模型。
3. 日记中的句子无法稳定回溯到具体图片。
4. 历史检索只能检索自由文本，时间、活动和证据难以过滤。
5. 更换模型或提示词后，视觉理解和写作变化混在一起，无法分别评测。

三层模型将问题拆开：

- Asset 回答“原始证据是什么、在哪里”。
- Event 回答“从证据中能确认发生了什么”。
- Diary 回答“怎样把事件写成用户想读的表达”。

## 3. Asset：稳定的原始证据身份

核心代码格式：

```python
class AssetProcessingStatus(StrEnum):
    UPLOADED = "uploaded"
    PROCESSED = "processed"
    FAILED = "failed"


class AssetResponse(BaseModel):
    id: str
    sha256: str
    original_name: str
    media_type: str
    width: int
    height: int
    captured_at: datetime | None = None
    size_bytes: int
    processing_status: AssetProcessingStatus = AssetProcessingStatus.PROCESSED
    failure_code: str | None = None
    deduplicated: bool = False
```

设计重点：

- `id` 是业务稳定标识，客户端和模型引用它，不暴露文件路径。
- `sha256` 用于内容去重和缓存键，文件名相同不代表内容相同。
- `captured_at` 保留 EXIF 时间，为时间线排序和时间过滤提供依据。
- 原图和处理后图片保存在对象目录，SQLite 只保存路径和元数据，避免数据库膨胀。
- `processing_status/failure_code` 将媒体处理变成可观测状态，而不是只有成功或抛异常。

高频追问：为什么不用文件路径做 ID？

答题要点：路径会因容器、迁移和存储策略变化；业务 ID 稳定、可授权、可隐藏内部目录，并能作为数据库外键和模型引用。

## 4. Event：视觉事实与自然语言之间的可信边界

核心代码格式：

```python
class EventCreate(BaseModel):
    start_time: datetime | None = None
    end_time: datetime | None = None
    source_ids: list[str] = Field(min_length=1, max_length=12)
    place_text: str | None = Field(default=None, max_length=200)
    people: list[str] = Field(default_factory=list, max_length=30)
    activity: str = Field(min_length=1, max_length=500)
    visible_facts: list[str] = Field(min_length=1, max_length=30)
    uncertain_claims: list[str] = Field(default_factory=list, max_length=30)
    tags: list[str] = Field(default_factory=list, max_length=30)
    confidence: float = Field(ge=0, le=1)
```

关键校验格式：

```python
@model_validator(mode="after")
def validate_time_range(self) -> "EventCreate":
    if self.end_time is not None and self.start_time is None:
        raise ValueError("end_time requires start_time")
    if (
        self.start_time is not None
        and self.end_time is not None
        and self.end_time < self.start_time
    ):
        raise ValueError("end_time must not be earlier than start_time")
    return self
```

设计重点：

- `source_ids` 至少一个，保证 Event 不是无来源的模型陈述。
- `visible_facts` 与 `uncertain_claims` 分开，防止“有键盘”被保存成“正在学习”。
- `start_time/end_time` 支持缺失，但不允许不合法时间范围。
- `confidence` 是 0～1 的事件级质量信号，可用于人工复核、拒答和评测。
- `tags` 服务过滤和检索，不要求从自由文本再次解析类别。
- Event 与 Asset 使用带 `position` 的多对多关系，既保留多个证据，也保留输入顺序。

高频追问：为什么 Event 不直接保存模型的一段描述？

答题要点：自由文本难以校验、合并、过滤和评测。结构化字段允许分别评估事实、推测、时间和引用，并支持后续检索和日记风格复用。

## 5. Diary：表达层，而不是新的事实层

核心代码格式：

```python
class DiaryStyle(StrEnum):
    NATURAL = "natural"
    MINIMAL = "minimal"
    ENGLISH = "english"


class DiaryParagraphCreate(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    event_ids: list[str] = Field(min_length=1, max_length=30)
    source_ids: list[str] = Field(min_length=1, max_length=30)


class DiaryCreate(BaseModel):
    style: DiaryStyle
    title: str | None = Field(default=None, max_length=200)
    body: str = Field(min_length=1, max_length=50000)
    user_input: str | None = Field(default=None, max_length=5000)
    prompt_version: str = Field(min_length=1, max_length=100)
    provider: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=200)
    paragraphs: list[DiaryParagraphCreate] = Field(min_length=1, max_length=100)
```

设计重点：

- Diary 只负责组织和表达 Event，不重新解释原图。
- 每个段落同时引用 Event 和 Asset：Event 提供语义来源，Asset 提供最终原始证据。
- 改写 `natural/minimal/english` 风格时复用 Event，不重复进行昂贵的视觉调用。
- 保存 `prompt_version/provider/model`，方便复现、A/B 对比和问题追踪。
- `user_input` 与视觉事实分开，后续可以定义冲突处理规则。

高频追问：段落为什么既引用 Event，又引用 Asset？

答题要点：只引用 Event 时，客户端还要二次查询才能展示原图；只引用 Asset 时，不知道段落依据的是哪个结构化判断。双引用同时满足语义追踪和 UI 证据回看。

## 6. 数据库关系为什么这样设计

```text
assets <- event_assets -> events
events <- diary_paragraph_events -> diary_paragraphs -> diaries
assets <- diary_paragraph_assets -> diary_paragraphs
```

设计选择：

- Event 与 Asset 是多对多：一组图片可支持一个事件，一张图片也可能支持多个事件。
- Diary 与 Paragraph 是一对多：引用粒度必须落到段落，而不是整篇正文。
- Paragraph 与 Event/Asset 是多对多：一段话可能综合多个事件和多张证据图。
- 关系表带 `position`：数据库关系默认无序，但时间线、素材顺序和段落引用需要稳定顺序。
- 外键限制未知引用：不存在的 Asset/Event 不能写入日记证据链。

## 7. 这套设计怎样降低幻觉

它不能保证模型永不犯错，但建立了四道可验证防线：

1. 输入边界：Event 必须引用本次输入中的 Asset。
2. schema 边界：事实、推测、时间和置信度有明确字段与类型。
3. 生成边界：Diary 只能读取 Event 和用户补充，不能自由回看并重新解释图片。
4. 展示边界：每段 Diary 都能回到 Event 和原图，用户可核验。

因此项目评测可以量化：

- schema 通过率。
- 引用正确率。
- 无依据断言率。
- 事实与推测混淆率。
- 风格重写的视觉调用节省比例。

## 8. 方案取舍与诚实边界

### 为什么不把所有内容放一个 JSON 字段

开发快，但缺少外键、查询和局部更新能力；Event/Diary 的核心引用使用关系表，列表型描述才使用 JSON 文本。

### 为什么 MVP 使用 SQLite

当前是单用户、本地优先应用，SQLite 无额外服务、易于 Docker 复现。并发写入、多人共享或远程部署出现真实需求后再迁移 PostgreSQL。

### 为什么 Event confidence 不能等于真实概率

它是模型/系统的质量信号，不是校准后的统计概率。需要通过评测集做校准，不能只相信模型自报置信度。

### 当前尚未完成什么

- Event schema 和数据库已实现。
- 多图 Event 真实抽取属于 Day 9，不能提前声称完成。
- Event 去重和时间线已在 Day 10 落地；Diary 三风格生成、重写与编辑已在 Day 11 落地并通过真实 Provider 验收；Day 12 的 Event 检索文档、FTS5、Python 向量/RRF、一致性与真实 Docker 默认检索已通过，真实 FAISS/训练 embedding 仍是 OPEN-007；Day 13 的 grounded 历史问答、Event/Asset/Diary 引用、拒答与审计已通过真实 Provider 验收。

## 9. 面试表达模板

### 30 秒版本

“我把 MemoLens 设计成一个有证据约束的复合 AI 系统，而不是让单个 VLM 从图片直接写日记。MiniCPM-V 负责感知，DeepSeek 等文本模型负责写作，中间通过 Event 这一类型化、携带证据的语义中间表示交接。Asset 保存原始证据，Event 区分可见事实与推测，Diary 只负责表达且每段都能回到 Event 和原图。这样两个模型可以独立替换和评测，风格改写也不需要重复视觉调用。”

### 2 分钟版本提纲

1. 先讲直接图片到日记的幻觉和不可追踪问题。
2. 解释三层职责和核心字段。
3. 解释多对多关系及段落双引用。
4. 说明缓存复用、RAG 和评测如何因此受益。
5. 最后承认 confidence 仍需校准、SQLite 适用单用户 MVP 等边界。

## 10. 必须反复复习的面试问题

1. 为什么不直接让多模态模型根据图片生成日记？
2. Asset 为什么需要业务 ID、SHA-256 和原图/派生图双路径？
3. `visible_facts` 与 `uncertain_claims` 分离能解决什么，不能解决什么？
4. Event 与 Asset 为什么是多对多关系，为什么还要保存顺序？
5. Diary 段落为什么同时引用 Event 和 Asset？
6. 三层设计如何减少重复模型调用和费用？
7. 这套模型如何支持历史记忆 RAG？
8. 如何评测 Event 是否忠于图片，而不只看 JSON 合法？
9. 为什么 MVP 选 SQLite，什么条件会触发 PostgreSQL 迁移？
10. 如果 Event 本身抽错了，Diary 的证据链还有意义吗？应该怎样补救？
11. 为什么称它为“异构模型级联”或“复合 AI 系统”，而不是简单的两次模型调用？
12. `Event` 为什么既是领域对象，也是 Typed Semantic IR 和接口契约？
13. 这套设计与专用 Agent 有什么共同点，为什么当前还不算严格的 Multi-Agent？
14. 它与 Mixture of Experts 有什么区别？哪些步骤可以并行，哪些必须顺序执行？

## 11. 复习节奏

自动化应按不同角度重复，而不是原题机械复读：

- 第 1 次：字段与数据关系。
- 第 2 次：设计动机与替代方案。
- 第 3 次：幻觉、证据和评测。
- 第 4 次：缓存、成本和 RAG 的下游收益。
- 第 5 次：反例、缺陷与系统演进。

建议间隔：首次学习后第 1、3、7、14 天复现，并在新代码改变 schema 时立即加入一次更新题。
