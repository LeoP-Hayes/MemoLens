# 第二周进度报告

> 开始日期：2026-07-11
> 当前进度：Day 8～Day 14 及第二周出口验收已完成；第三周等待完整 Xcode 工具链

## Day 8：Asset、Event、Diary 数据模型

### 已完成

- 新增 `AssetProcessingStatus`、`EventCreate/EventRecord`、`DiaryCreate/DiaryRecord`、段落引用和生成任务 schema。
- Event 校验时间范围、1～12 个唯一来源、可见事实、推测、标签和 0～1 置信度。
- Diary 支持自然叙事、极简复盘和英文三种风格，每个段落必须关联 Event 与 Asset。
- 新增 schema migration v1 和 `schema_migrations` 版本表。
- 对第一周 `assets` 原地增加 `processing_status/failure_code`，不删除旧数据。
- 新增 `events/event_assets/diaries/diary_paragraphs` 及段落引用关系表。
- 新增 `generation_jobs`、幂等键和合法状态迁移。
- 实现 Event、Diary、GenerationJob 的写入与读取。
- 新增旧库迁移、往返存储、非法数据、未知引用、幂等任务和状态迁移测试。

### 验收结果

| 验收项 | 结果 |
| --- | --- |
| 旧数据库原地升级且数据保留 | 通过 |
| migration 重复执行不重复建表 | 通过 |
| Event 入库/读回 | 通过 |
| Diary 段落、事件和素材引用入库/读回 | 通过 |
| 空来源、错误时间、越界置信度和空白事实拒绝 | 通过 |
| 未知 Event/Asset 引用拒绝 | 通过 |
| GenerationJob 幂等键与状态迁移 | 通过 |
| pytest | 35 项通过 |
| Ruff | 通过 |

### 真实本地数据库迁移

- migration：`1 / day8_domain_models`。
- 原有数据保留：5 条素材、3 条模型调用。
- 新表初始为空：0 Event、0 Diary、0 GenerationJob。
- 迁移前备份：`data/memolens.db.pre-day8.bak`（已被 Git 忽略）。

### 交付物

- `backend/app/domain.py`
- `backend/app/db.py`
- `backend/tests/test_domain.py`
- `docs/architecture/domain-models.md`

## Day 9：多图 Event 抽取

### 已完成

- 新增版本化 `event_extraction_v1` 至 `v5`；v5 增加 Grounded VisualAnswer fallback 和确定性 Event Adapter。
- 新增 `POST /api/v1/events/extract`，请求限定 3～8 个唯一 Asset。
- 按请求顺序传递 `position/asset_id/captured_at` 和图片。
- 新增 `EventExtractionOutput`，支持合法 Event 列表或明确的证据不足结果。
- 强制 Event 来源非空、引用属于输入集合、事实与推测分字段且不得重复。
- v5 直接 Event 输出非法、引用非法或明确证据不足时，切换到一次 Grounded VisualAnswer fallback；fallback 仍非法时使用稳定错误码，整个请求最多调用模型两次。
- 合法 Event 写入 `events/event_assets`，关联顺序保持不变。
- 记录素材数、token、延迟、费用估算、成功状态和错误码。
- 结构失败只记录 finish reason、token、长度和校验错误位置/类型，不记录完整模型原文、图片或 API Key。

### 自动化验收

| 验收项 | 结果 |
| --- | --- |
| Mock 3 图生成并持久化 Event | 通过 |
| Mock 8 图上限生成并持久化 Event | 通过 |
| 2 图、9 图、重复 Asset 拒绝 | 通过 |
| 输入顺序和拍摄时间进入模型消息 | 通过 |
| 非法 JSON 修复一次并累计 token | 通过 |
| 输入外引用修复后仍拒绝 | 通过 |
| 证据不足返回空 Event 而不猜测 | 通过 |
| 稳定错误映射且不泄漏内部错误 | 通过 |
| pytest | 63 项通过 |
| Ruff | 通过 |
| Docker 重建 | 通过 |

### 真实 Provider 验收

- 容器确认使用 `minicpm_v / MiniCPM-V-4.6-Instruct`，API Key 已配置。
- 四张橘子图真实调用返回合法 `insufficient_evidence=true`，验证了真实拒答路径。
- 五张咖啡过程图 v1 真实调用在一次修复后仍返回 `invalid_model_response`。
- 脱敏诊断确认首次输出正常结束但三个 Event 均缺 `confidence`，通用修复又返回了错误的 Event 类型，不属于 token 截断。
- Provider 已增加缺失 confidence 的保守 `0.0` 窄归一化，并把具体字段错误注入修复提示；输出上限恢复为 800。
- v2 五图再次调用在首次 schema 修复后返回结构合法但不合理的 `insufficient_evidence=true`；v3 同时覆盖两条路径：首次合法拒答时追加一次重检，首次 schema 非法时在原修复提示中加入逐图证据规则。整个请求最多两次调用，持续拒答或非法重检都有稳定边界。
- 最新 v3 真实修复输出已包含 Event，但出现 `visible_facts` 字符串和不完整 sibling；Provider 仅包装非空字符串列表，并只在已有合法 Event 时丢弃不完整候选。全部候选都非法时仍返回稳定错误。
- v3 归一化后的合法 Event 仍因模型缩写长 Asset ID 而触发 `invalid_model_citation`；v4 改用 `src_1...src_n`，在 Provider 边界确定性映射回真实 ID，全部未知引用仍拒绝。
- v4 仍会在 Event schema 修复后过度拒答；v5 不再继续要求模型修完整 Event，而是用第二次简单视觉证据调用生成 Grounded VisualAnswer，再由代码确定性构造 Event。响应暴露 `extraction_strategy`，两次 usage 累计。
- v5 五张咖啡素材真实回归成功：`grounded_fallback` 返回并持久化 Event `evt_87703b8cd0f347189949b0e31e6dbe92`，引用属于输入集合，延迟约 1486 ms，Day 9 正向工程验收通过。
- 真实结果只引用一张素材，activity 仍包含未被 citation 完整覆盖的步骤，并出现 “the user” 和字符串 `no` uncertainty；这些 grounding 质量问题进入 `OPEN-005` 与 Day 14 评测，不表述为已解决。

### 交付物

- `backend/app/prompts/event_extraction_v1.py`
- `backend/app/prompts/event_extraction_v2.py`
- `backend/app/prompts/event_extraction_v3.py`
- `backend/app/prompts/event_extraction_v4.py`
- `backend/app/prompts/event_extraction_v5.py`
- `backend/app/services/events.py`
- `backend/tests/test_event_extraction.py`
- `docs/features/event-extraction.md`

## Day 10：Event 时间线、去重与证据映射

### 已完成

- 新增 `POST /api/v1/events/timeline`，接收 1～100 个唯一、已持久化 Event ID。
- Event 显式时间优先；否则使用关联 Asset 最早 EXIF 时间。
- 完全无时间的 Event 标记 `unknown`，按素材上传时间和请求位置稳定排序。
- 采用 30 分钟窗口、活动/事实/标签相似度和共享素材进行确定性、可解释去重。
- 地点冲突或语义明显不相关时不合并。
- 合并结果保留全部原始 `event_ids`、`source_ids`、事实、推测、标签和合并理由，不修改原始 Event。
- 复用 Day 8 的 `event_assets` 多对多关系获取 EXIF 与上传顺序，不创建重复证据表。

### 自动化验收

| 验收项 | 结果 |
| --- | --- |
| 跨午夜排序 | 通过 |
| 缺失 EXIF 的稳定上传顺序和 unknown 标记 | 通过 |
| Event 显式时间优先 | 通过 |
| 重复图片 Event 合并并保留全部证据 | 通过 |
| 时间接近且语义相似的 Event 合并 | 通过 |
| 共享素材但描述冲突时不合并 | 通过 |
| 未知 Event 与重复请求 ID 拒绝 | 通过 |
| 全量 pytest | 69 项通过 |
| Ruff | 通过 |

### 真实 API 冒烟验收

- 本地 Docker 使用真实 Event `evt_87703b8cd0f347189949b0e31e6dbe92` 调用 `/api/v1/events/timeline` 成功。
- Event 无 `start_time`，服务从关联 Asset 得到 `timeline_time=2026-07-12T09:57:22` 和 `time_status=asset_exif`。
- 单 Event 输入正确返回 `merge_count=0`、空 `merge_reasons`，且 Event/Asset 引用未丢失。
- 新旧两个真实咖啡 Event 再次调用时间线后，正确得到 `input=2`、`output=1`、`merge=1`。
- 合并项保留两个 Event ID 和五个 Asset ID；理由包含共享素材、`semantic_similarity=0.88` 和 `time_distance_seconds=49`。
- 至此真实排序、证据映射和多 Event 合并主链路均通过。前置抽取曾耗时约 98.7 秒，已登记为 `OPEN-006`，当前不阻塞 Day 11。

## Day 11：三种 Diary 风格与生成 API

### 已完成

- 新增 `diary_natural_v1`、`diary_minimal_v1`、`diary_english_v1`。
- Diary 只接收 Event JSON 和用户补充，不读取图片。
- 模型生成短 `event_refs`，Service 确定性映射真实 Event/Asset 引用。
- 新增生成、查询、编辑和风格重写 API；重写创建新 Diary 并复用原 Event。
- 编辑只改变标题/段落文本，段落证据关系保持不变。
- 用户补充冲突保存到 Diary `conflicts`，schema migration v2 兼容旧数据库。
- 非法 Diary JSON、未知 Event 引用和 Event 遗漏最多修复一次。

### 自动化验收

| 验收项 | 结果 |
| --- | --- |
| 相同 Event 生成三种风格 | 通过 |
| 段落 Event/Asset 引用持久化 | 通过 |
| 重写不调用视觉 QA/Event 抽取 | 通过 |
| 手动编辑保留引用 | 通过 |
| 用户冲突不覆盖 Event | 通过 |
| 非法输出修复与 token 累计 | 通过 |
| 全量 pytest | 79 项通过 |
| Ruff | 通过 |

### 真实 Provider 验收进度

- natural 真实生成成功，五个 Asset 引用完整，延迟约 481 ms。
- minimal 首次真实重写结构正确但正文错误复制英文 activity；加入语言校验 + 一次修复后，真实复测返回中文正文与完整引用，延迟约 318 ms，`ISSUE-20260712-005` 已解决。
- english 真实重写成功，英文正文、Prompt 版本和 Event/五个 Asset 引用完整，延迟约 994 ms。
- 三种风格均创建独立 Diary 并复用同一 Event，没有重新执行视觉抽取；Day 11 真实 Provider 验收通过。

## Day 12：Event 混合检索与索引一致性

### 已完成

- schema migration v3 新增 `memory_documents` 和 FTS5 派生索引。
- 检索文本覆盖 Event 时间、活动、事实、推测、标签、人物、地点和关联 Diary 段落。
- 中文采用单字/双字 token；查询经过相同 tokenizer，避免 FTS 运算符注入和整句中文无法分词。
- 新增可复现 `hashing_multilingual_v1`、精确 Python cosine 和可选 FAISS `IndexFlatIP` adapter。
- 关键词与向量结果使用 RRF 融合，响应暴露子排名和实际 vector backend。
- 支持时间、标签和 Asset 过滤；向量不可用时降级为 FTS5。
- 搜索前基于 content hash 增量同步；新增、更新、删除和 Diary 变化都会刷新索引。
- 重建 API 从业务表恢复全部派生数据，并生成稳定 `index_version`。

### 自动化验收

| 验收项 | 结果 |
| --- | --- |
| 固定查询召回预期 Event | 通过 |
| Diary 片段参与召回 | 通过 |
| 时间/标签/Asset 过滤 | 通过 |
| FTS5 + vector + RRF | 通过 |
| 向量故障降级 FTS5 | 通过 |
| Event 更新/删除索引一致性 | 通过 |
| 重建版本可复现 | 通过 |
| 全量 pytest | 90 项通过 |
| Ruff | 通过 |

### 可信边界与下一步

真实 Docker 成功索引 2 个咖啡 Event；重建与搜索均返回 `index_version=a8075b233b949f86`。查询“咖啡 拉花”时，五素材综合 Event 同时获得 keyword/vector 第 1 名，RRF score 正确；实际后端为 `python_cosine` 且未降级。Day 12 默认主链路验收通过。

当前环境未安装 FAISS/NumPy，hashing embedding 仍是词法向量基线；真实 FAISS 和训练型 semantic embedding 继续由 `OPEN-007` 跟踪。Day 12 完成后，项目进入 Day 13 历史记忆问答、引用与拒答。

## Day 13：历史记忆问答、引用与拒答

### 已完成

- 新增 `memory_answer_v1` 和 text-only `answer_memory` Provider 接口。
- 从问题解析显式日期、今天/昨天、单用户主体和图片/视频/文档媒体类型。
- 日期冲突、过滤后为空和 hashing 向量-only 候选由代码直接拒答，不调用模型。
- 模型只接收通过词法证据门控的检索上下文和短 `event_ref`。
- 最终响应确定性返回 Event、Asset、Diary、Paragraph、时间和 evidence。
- 模型可对相关候选中仍缺少答案的问题继续结构化拒答。
- schema migration v4 记录候选、最终引用、状态、延迟和错误码。

### 自动化验收

| 验收项 | 结果 |
| --- | --- |
| 日期/主体/媒体类型解析 | 通过 |
| 日期冲突不调用模型 | 通过 |
| 空检索和媒体不匹配拒答 | 通过 |
| Event/Asset/Diary/Paragraph 引用 | 通过 |
| 模型结构化拒答 | 通过 |
| 未知引用修复与 usage 累计 | 通过 |
| Provider 错误审计 | 通过 |
| 全量 pytest | 101 项通过 |
| Ruff | 通过 |

### 下一步

使用真实咖啡记忆分别验证可回答问题和无证据拒答；回答 claim 到 citation 的逐句对齐进入 `OPEN-008` 和 Day 14 评测。

### 真实 Provider 验收进度

- 火箭无证据问题约 8 ms 由代码正确拒答，引用为空。
- 反向日期范围约 0.13 ms 直接拒答，`date_conflict=true`，候选和引用为空。
- 咖啡问题首次误把 Event `created_at` 当作开始时间；移除 storage metadata 并强化时间 Prompt 后，真实回归正确回答 EXIF 时间 `09:56:33`，只引用支持答案的综合 Event，并返回五个 Asset、四个 Diary/Paragraph，延迟约 854 ms。`ISSUE-20260712-006` 已解决。
- 可回答、无证据和日期冲突三条真实路径均通过；Day 13 验收完成。

## Day 14：核心评测集与第二周回归

### 当前进度

- 已建立 `eval/fixtures/core_v1.jsonl`，共 25 条具备唯一 ID、任务轨道、预期合同、指标标签、来源和隐私标签的 fixture。
- `eval/run_core_eval.py` 每条自动化 fixture 使用独立的临时 SQLite、Mock Provider 与动态生成的纯色 JPEG；不读取 `.env`、不访问网络、不写入图片或模型原文。
- 初始 Mock 运行的 22 条自动化用例全部通过：schema、引用关系和拒答合同的固定集通过率均为 `1.0`；P50/P95 仅用于该本机 Mock 基线，不能与真实 Provider 延迟比较。
- 3 条人工评审入口对应 `OPEN-004/005/008`：动作 claim 是否有 citation 支持、是否无依据推断“用户本人”、以及 Memory Answer 每条 claim 是否能回到 Event/evidence。

### 首轮真实 Provider 运行

- 在所有者明确授权的前提下，27 张素材均完成视觉审查并保持 `private_eval_only`；含人脸、聊天、日历、收据和屏幕内容的图片不得作为公开或开源演示素材。
- 新增 25 条真实 API case，覆盖 VQA、OCR、Event 抽取、Timeline、三种 Diary、Search 和 Memory Answer。运行器只记录状态、数量、策略和延迟，不保存图片、模型原文、OCR 文本或 API Key。
- `minicpm_v / MiniCPM-V-4.6-Instruct` 首轮运行：10/25 条获得 HTTP 200 合同结果，15/25 条失败。前段有多个 `502`，表示真实模型输出未满足现有结构合同；后段出现 `503`，表示上游暂不可用或频率限制。Timeline 和本地 Search 在已有 Event 上正常返回。
- 因此该批结果只能作为**可靠性基线**，不能计算 grounding、claim 支持率或无依据断言率；运行器已补充节流和一次有限可恢复重试（HTTP `429/503` 或应用明确声明 `retryable=true`），后续复测必须保存独立结果文件并人工核对 `ground-truth-v1.md`。
- 已定位并修复一个 QA P1 合同兼容问题：`VQA-002` 的第一次模型输出把 citation 写成非对象，修复回合则遗漏 `confidence`。客户端现在只将缺失的 confidence 默认成保守的 `low`，不自动制造 citation 或 evidence；同一 case 的修复后真实复测获得 HTTP 200。新诊断只记录字段路径、类型、长度和 token 数，未记录模型原文。
- 评测脚本现在支持 `--case-id` 隔离复测；若前置 Event 失败，依赖的 Timeline/Diary 会标为 `skipped_upstream_failure`，不再以 `KeyError` 误计入 Provider/业务失败。

### 历史 V4.6 人工审核聚合

- 新增 `eval/aggregate_manual_reviews.py`，只读取 Git 忽略目录中的合并审核 JSONL，并严格校验单行 JSON、`complete=true`、reviewed 状态、verdict 枚举和 fixture 唯一性。公开输出不包含 fixture ID、回答文字、claim、审核备注或素材 ID。
- 27 张授权素材已逐一复核，25 个历史 V4.6 case 已全部人工核对。跨首轮、隔离复测、本地缓存、数据库审计和确定性重放选择可审计的最佳现有证据后，共有 16 个合同成功 case 可做语义审核，8 个合同失败，1 个因上游失败跳过。
- `eval/results/manual_review_v1.jsonl` 的 case 状态覆盖率为 `1.0`。16 个适用 case 为 `10 supported / 4 partially_supported / 2 unsupported`；41 条适用 claim 为 `34 supported / 4 partially_supported / 3 unsupported`；14 个适用 citation 全部正确。
- 对应比率仅用于当前私有 core_v1：case fully-supported `0.625`、case unsupported `0.125`、claim fully-supported `0.8293`、unsupported-claim `0.0732`、citation correctness `1.0`。9 个无语义输出 case 保持 `not_applicable`，不进入 grounding/claim 分母。
- 校验器已确认一份合并审核文件合法，并能准确拒绝现存的多行展开伪 JSONL。原子写入运行器仍输出规范 JSONL；后续人工合并必须通过 `--check-only` 后才能进入公开聚合。
- 审核发现 `OCR-002` 的 repair 指令泄漏被当作合法 answer，以及 `SRH-002` 空检索仍被运行器按 HTTP 200 计为 contract passed；两者已进入问题日志。`EVT-001` 的有序步骤表达和 `EVT-002` 的第三图 coverage 仅为 partially supported。

### 2026-07-15 P1 修复与网络对照

- QA Provider 在 schema/citation 校验后新增 repair 指令泄漏检测；命中时拒绝输出。Prompt/缓存版本从 `visual_qa_v1` 升级为 `visual_qa_v2`，避免旧坏缓存绕过新校验。
- 真实 runner 为 Search 和相关 Answer 增加 Event alias 依赖、目标 Event、最小结果数、拒答与 citation 数断言；HTTP contract 和 semantic assertion 分开统计。真实复测已确认上游 Event 失败时 `SRH-001/002` 均为 `skipped_upstream_failure`。
- runner 的一次重试扩展到 MemoLens 明确返回 `retryable=true` 的应用错误；不可重试的 `provider_rejected_request` 不会反复调用。
- 更换 Wi-Fi 后发现 Docker daemon/eval 容器仍配置 Proxy。切换 System Proxy 并重启后，宿主机可访问 Provider，Docker 容器仍为 `No route to host`。评测降级到宿主机独立端口和 `/tmp` SQLite，避免污染开发数据库；`docker-compose.eval.yml` 不再用空值覆盖 Docker Desktop Proxy。
- 认证 Provider catalog 仅返回 `MiniCPM-o-4.5`，历史配置的 `MiniCPM-V-4.6-Instruct` 已不可路由。healthcheck 现在验证配置 model ID，缺失时返回 `provider_model_unavailable`；本地配置更新为 o-4.5，历史结果保留原标签。

### MiniCPM-o-4.5 完整人工基线

- 同一模型、同一 25-case fixture 的合同结果为 25/25；人工 case verdict 为 13 supported / 11 partially supported / 1 unsupported。
- 49 条 claim 为 34 supported / 8 partially supported / 7 unsupported；25 个 citation verdict 为 23 correct / 2 incorrect。公开汇总状态为 `complete_manual_review_baseline`。
- `EVT-003` 正确抽出四个独立 Event。修复 runner 的 source-based multi-Event alias 后，`TML-003` 为 4->4、merge=0，`SRH-002` 徒步 Event 为 keyword/vector rank 1。
- `EVT-004` 是唯一 case-level unsupported：四张仅物类相同的柑橘图被合成一次 Event。`EVT-001` 顺序错误继续传播到 Diary/Answer；`OCR-002/003` 暴露计划和聊天时间边界；`ANS-003` 暴露文本拒答与结构状态不一致。

### Day 14 P1 语义修复回归

- 新增 `visual_qa_v3`：计划/聊天截图必须显式回答发生状态不可由截图确认；`OCR-002` 真实复测从“尚未发生”修复为“无法判断是否发生”。
- 新增 `event_extraction_v6`：要求全输入 source coverage；同类物体的主题聚合按逐图事实拆分；visible facts 不支持的点餐/饮用/观看等 activity 确定性降级；无顺序证据的多图 Event 写入 uncertainty。
- 新增 `memory_answer_v2`：文字拒答必须与 `insufficient_evidence/citations` 一致；Event 已声明顺序未知时不得输出编号步骤。两次模型都违规时，只从已引用 visible facts 生成无序事实回答。
- 8 个目标 case 全部完成真实运行和人工审核：5 supported / 3 partially supported / 0 unsupported；20 条 claim 为 17 supported / 1 partially supported / 2 unsupported；7/8 citation 正确。该定向集与 25-case 全量基线分别保存，不直接混算。
- `EVT-004` 已变为四个单来源 Event；`ANS-003` 正确拒答且零引用；`ANS-001` 不再传播错误奶液/咖啡液顺序。当时记录的 `OCR-003` UI `10:19` 结论后来经原图复核确认是人工误标；`1019` 实为消息正文。

### Day 14 v7 完整修复基线

- 发布 `visual_qa_v4 / event_extraction_v7 / diary_*_v2 / memory_answer_v2`。Event 新增结构化 `sequence_edges`、SQLite migration v5、Timeline/Memory 传播和严格状态转换证据门槛；伪 `captured_at` 与流程常识边会被删除。
- Diary v2 不再把 visible_facts 数组顺序写成步骤；缺少顺序不确定性同样触发修复，两次违规后用已引用事实生成安全段落。
- Memory 服务层为主观状态问题增加确定性拒答，为无关问题增加查询锚点，为程序性问题增加动作证据门槛。`ANS-003/004` 隔离复测均为正确拒答且零引用。
- 完整 25-case 加隔离复测全部完成最终状态与人工审核：21 supported / 4 partially supported / 0 unsupported；49 条 claim 为 45 supported / 4 partially supported / 0 unsupported；25/25 citation 正确。公开汇总为 `eval/results/manual_review_day14_v7_full.jsonl`。
- 重新浏览 `OCR-003` 原图确认旧审核误标：`1019` 位于消息气泡内，真实 UI 时间为“昨天 15:39”。最终审核按原图纠正，不沿用错误历史结论。

当前保留三条不混算的基线：历史 V4.6 快照用于失败归因；初始 o-4.5 完整快照用于修复前比较；Day 14 v7 完整快照用于当前质量边界。Mock 汇总中的人工指标继续保持空值。

下一步提高严格顺序证据的召回：为事实增加 source 对齐或独立状态转换提取回合，争取恢复 `latte_006 -> latte_005`，但不降低当前证据门槛。VQA 的四个 partial 继续通过对象类别置信度优化。Docker VM 出站作为独立部署问题跟踪，不再阻塞宿主机可重复评测。

## 第二周出口验收

- 排序规则下沉到统一 Event service，不再只存在于真实 Provider 适配器。
- 新增 8 图端到端出口回归：逆序上传带唯一 EXIF 时间的图片，Event 生成 7 条完整时间边，Timeline 保留顺序，Diary 引用全部素材；无时间图片仍不使用输入位置补序。
- 2026-07-15 全量 157 项 pytest 与 Ruff 通过；`core_v1` 25 条 fixture 重跑，22 条自动项通过、0 失败，3 条人工项沿用已经完成的 Day 14 v7 独立审核。
- 第二周七项出口标准全部有可重复证据，详细门禁见 `docs/reports/week-2-exit.md`。
- 第三周入口门禁随后已通过：Xcode 26.6、Swift 6.3.3 和 iOS 26.5 Simulator 可用；Day 15 已完成。2026-07-15 的 Day 1～15 整理审计、Docker 重建与最新回归见 `docs/reports/pre-week3-audit-2026-07-15.md`。
