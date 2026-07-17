# MemoLens 领域模型与存储设计

> 当前版本：schema migration v1-v6；v1 是 Day 8 初始领域表，后续版本保持增量升级。
> 目标：为事件抽取、智能日记、记忆检索和可靠生成任务提供稳定数据合同。

面试表达、关键代码格式与高频追问见 [`interview-highlights-asset-event-diary.md`](../interview/interview-highlights-asset-event-diary.md)。

## 关系概览

```mermaid
erDiagram
    assets ||--o{ event_assets : supports
    events ||--o{ event_assets : cites
    diaries ||--|{ diary_paragraphs : contains
    diary_paragraphs ||--|{ diary_paragraph_events : grounds
    events ||--o{ diary_paragraph_events : referenced_by
    diary_paragraphs ||--|{ diary_paragraph_assets : cites
    assets ||--o{ diary_paragraph_assets : referenced_by
```

`generation_jobs` 独立维护长任务状态，通过 `result_type/result_id` 逻辑关联最终 Event、Diary 或索引结果。

Day 11 schema migration v2 为 Diary 增加 `conflicts_json`：用户补充与 Event 事实的冲突随 Diary 保存，但不反向修改 Event。写作模型使用短 `event_refs`，真实 Event/Asset 引用由服务确定性映射到已有段落关系表。

Day 12 schema migration v3 增加可重建的 `memory_documents` 和 `memory_documents_fts`。Event/Diary 业务表仍是事实源；检索文本、embedding 和 FTS row 都是带 content hash 的派生数据，可以增量同步或全量重建，不承担唯一数据保存职责。

Day 13 schema migration v4 增加 `memory_answer_runs` 审计表。它记录问题、解析过滤、检索候选、最终引用、状态、延迟和错误码，但不复制 Event/Asset/Diary 业务内容；最终引用仍通过已有领域关系实时读取。

Day 14 schema migration v5 为 Event 增加 `sequence_edges_json`，保存经过领域校验的素材先后证据，并传播到 Timeline 和 Memory Index。

post-release schema migration v6 扩展 Diary style 约束以支持 `detailed`。迁移通过重建 `diaries` 表保留既有 Diary，并在完成后执行 `foreign_key_check`。

## Asset

现有素材表保留上传和处理信息，Day 8 新增：

| 字段 | 含义 |
| --- | --- |
| `processing_status` | `uploaded/processed/failed`，旧数据迁移默认 `processed` |
| `failure_code` | 素材处理失败时的稳定错误码 |

不把图片二进制存进 SQLite；数据库保存原图和派生图路径、哈希、EXIF 时间及尺寸。

## Event

Event 是视觉事实抽取的稳定中间层，不等同于自然语言日记。

| 字段 | 约束 |
| --- | --- |
| `start_time/end_time` | 可缺失；有结束时间必须有开始时间，且结束不得早于开始 |
| `source_ids` | 1～12 个唯一素材，必须真实存在 |
| `place_text` | 可见或用户提供的地点文本；未知可为空 |
| `people` | 不强行识别人名；唯一非空字符串列表 |
| `activity` | 必填，去除空白后不得为空 |
| `visible_facts` | 至少一条可直接确认事实 |
| `uncertain_claims` | 推测单独保存，不混入可见事实 |
| `tags` | 去重标签，用于过滤和检索 |
| `confidence` | 0～1 |

Event 与 Asset 使用 `event_assets` 多对多表关联，并保存素材顺序。

## Diary

Diary 保存生成风格、正文、用户补充、模型和提示词版本。支持四种风格：

- `natural`
- `detailed`（约 250–450 个汉字、2–4 段；证据不足时允许更短）
- `minimal`
- `english`

日记必须至少包含一个段落。每个段落通过关系表同时引用：

- 一个或多个 Event。
- 一个或多个 Asset。

这样 iOS 可以从任意段落回看事件与原图，不需要从正文中猜测引用。

## GenerationJob

长任务状态：

```text
queued -> running -> succeeded
   |          |
   +----------+-> failed
```

终态不能回到运行态。`idempotency_key` 唯一，避免用户重复点击产生相同任务。

## Migration 策略

- `schema_migrations` 按整数版本记录已执行迁移。
- migration v1 对第一周数据库原地增加 Asset 状态字段并创建新领域表。
- migration v2-v6 分别增加 Diary conflict、Memory Index、Memory Answer audit、Event sequence edge 和 detailed Diary style。
- 迁移可重复调用；同一版本只执行一次。
- 真实本地数据库迁移前保留 `data/memolens.db.pre-day8.bak`。
- migration v1 实测保留原有 5 条素材和 3 条模型调用记录。

后续 schema 变化必须新增版本，不修改已经执行的 migration v1-v6。
