# Day 9：多图 Event 抽取

> 状态：当前运行 `event_extraction_v7`；v5 fallback 的真实五图结果保留为历史工程验收。
> API：`POST /api/v1/events/extract`
> 当前提示词版本：`event_extraction_v7`（保留 v1～v6 用于历史复现）

## 请求与响应

请求必须包含 3～8 个不重复、已经上传的 Asset ID：

```json
{
  "asset_ids": [
    "asset_001",
    "asset_002",
    "asset_003"
  ]
}
```

正常响应返回已经持久化的 Event：

```json
{
  "events": [
    {
      "id": "evt_...",
      "start_time": null,
      "end_time": null,
      "source_ids": ["asset_001", "asset_002"],
      "place_text": null,
      "people": [],
      "activity": "观察桌面上的水果",
      "visible_facts": ["桌面上放着橙色水果"],
      "uncertain_claims": ["无法确认水果的具体品种"],
      "sequence_edges": [],
      "tags": ["水果"],
      "confidence": 0.86,
      "created_at": "...",
      "updated_at": "..."
    }
  ],
  "insufficient_evidence": false,
  "uncertainty": null,
  "provider": "minicpm_v",
  "model": "MiniCPM-o-4.5",
  "prompt_version": "event_extraction_v7",
  "extraction_strategy": "grounded_fallback",
  "latency_ms": 0
}
```

图片损坏、不可辨认或完全无法形成事件时，不强行生成事实：

```json
{
  "events": [],
  "insufficient_evidence": true,
  "uncertainty": "图片内容不可辨认"
}
```

实际响应还会包含 provider、model、prompt_version、extraction_strategy 和 latency_ms。

## 数据流

```text
EventExtractionRequest（3～8 个 Asset ID）
  -> 按请求顺序读取 Asset 与处理后图片
  -> 附加 position / asset_id / captured_at
  -> v7 尝试直接 EventExtractionOutput
       -> 合法 Event：direct_event
       -> 非法结构/引用/拒答：第二次 Grounded VisualAnswer
            -> citations/evidence/uncertainty
            -> 确定性 Event Adapter
            -> grounded_fallback
  -> Pydantic EventExtractionOutput 与引用校验
  -> 输入集合内 source_ids 引用校验
  -> v7 全输入 coverage / topic aggregation / uncertain activity / sequence edge 安全门
  -> 模型 captured_at 边丢弃；真实元数据边由程序生成
  -> 不满足同一对象前后状态合同的 visual_state_transition 边丢弃
  -> v7 直接路径失败时切换 Grounded fallback，不执行第三次调用
  -> Event 与 event_assets 持久化
  -> 返回 EventRecord 列表
```

Day 9 只保留输入顺序并传递拍摄时间，不做事件去重、合并和最终时间线排序；这些属于 Day 10。

## 可信边界

- `visible_facts` 至少一条，只保存图片直接可见的事实。
- `uncertain_claims` 单独保存不能确认的推测。
- 同一句陈述不能同时出现在两个字段。
- 每个 Event 至少引用一个输入素材。
- v7 要求每张输入都进入某个 Event；缺少 source coverage 时切换 Grounded fallback，fallback 仍缺图则返回 `invalid_model_citation`。
- “相同物类/不同状态/展示合集”且一图一事实、没有人物/地点/时间证据的多图 Event 会确定性拆成单来源 Event。
- activity 中没有 visible fact 支持的点餐、饮用、观看、享受等动作会降级为 visible facts 概括并降低 confidence。
- 多图 Event 没有时间或状态转换证据时会显式记录顺序未知，避免输入顺序传播成用户经历顺序。
- `sequence_edges` 只允许 `captured_at` 和 `visual_state_transition`。端点必须属于当前 Event、不能重复或成环；视觉边必须明确比较前后画面中同一对象的状态，常见制作流程和文件输入顺序不算证据。
- v5 直接 Event 路径返回非法 JSON 或 schema 时切换到 Grounded fallback；fallback 仍非法时返回 `invalid_model_response`。
- v5 直接 Event 路径明确证据不足时也会进行一次独立 Grounded fallback；只有 fallback 同样证据不足时才返回空 Event 列表，不把猜测写入数据库。

## 版本化提示词

提示词保存在 `backend/app/prompts/event_extraction_v1.py` 至 `event_extraction_v7.py`，业务服务通过版本注册表读取。当前配置：

```text
MEMOLENS_EVENT_EXTRACTION_PROMPT_VERSION=event_extraction_v7
MEMOLENS_MODEL_MAX_OUTPUT_TOKENS=800
```

v1～v6 保留用于历史复现。v7 继承 v6 的 direct/fallback、安全 coverage、grouping 与 activity grounding，并增加结构化 `sequence_edges` 合同。SQLite migration v5 将边保存为 `sequence_edges_json`；Timeline、Diary、Memory Index 和 Grounded Answer 都能读取该字段。当前严格策略优先避免假顺序，本轮完整评测仍未召回拿铁的奶液 -> 咖啡液状态边。

Grounded fallback 的 Adapter 只做确定性转换：citations 映射为 `source_ids`，citation evidence 变为 `visible_facts`，uncertainty 变为 `uncertain_claims`，high/medium/low 固定映射为 0.9/0.6/0.3。它不读取图片、不创造新的视觉事实。整个业务请求最多调用模型两次。

结构解析失败时，服务端日志只记录 attempt、finish reason、completion token、输出长度和 Pydantic 错误位置/类型，不记录完整模型原文、图片或 API Key。

Provider 只对已由真实日志确认、且不需要猜测语义的结构偏差做窄归一化：缺失 `confidence` 使用保守哨兵值 `0.0`；非空字符串形式的列表字段包装为单元素列表；同一输出存在至少一个完整合法 Event 时，可丢弃缺少核心字段的伪 Event sibling。归一化后仍执行完整 Pydantic 和引用校验；若所有候选都非法则保持失败。其他 schema 错误触发外部修复时，会附带脱敏的具体字段路径和错误类型。

首次输出若结构合法但为 `insufficient_evidence=true`，v3 最多追加一次独立证据重检：可辨认但无法合并的图片应拆为多个 Event；只有所有图片都不可描述时才继续拒答。重检输出非法时保留首次合法拒答，不返回新的 502；两次调用的 usage 会累计。若首次输出需要 schema/引用修复，相同的逐图证据规则直接并入该修复提示，不进行第三次调用。

## 自动化验收

当前覆盖：

- Mock 3 图与 8 图生成合法 Event 并入库。
- 2 图、9 图和重复 ID 请求被拒绝。
- 输入顺序与 `captured_at` 正确进入模型消息。
- 非法 JSON 只修复一次，并累计两次 token。
- 输入集合之外的引用在一次修复后仍被拒绝。
- 证据不足能够返回明确空结果。
- Provider 错误映射为稳定、安全的 API 错误码。
- Event/Asset 关联顺序在数据库往返后保持不变。
- `sequence_edges` 的未知端点、重复边和环被领域模型拒绝，SQLite 往返与 Timeline/Memory 传播有回归覆盖。
- 伪装为视觉状态转换的流程常识边被删除；不同 `captured_at` 的完整元数据序列由程序确定性生成。

本轮结果：63 项 pytest 通过，Ruff 通过；真实 v5 五图回归通过。

## 真实 v5 验收

- 输入：五张依次表示咖啡研磨、萃取、打奶泡和拉花的 Asset。
- 结果：HTTP 200，`insufficient_evidence=false`，`extraction_strategy=grounded_fallback`。
- 持久化 Event：`evt_87703b8cd0f347189949b0e31e6dbe92`。
- Provider：`minicpm_v / MiniCPM-V-4.6-Instruct`。
- 延迟：约 1486 ms。
- 引用：只包含输入集合内真实 Asset ID，没有 `src_*` 或输入外引用。
- 质量边界：本次只引用一张素材，activity 覆盖了 citation 未完全支持的多个步骤，并出现 “the user” 与字符串 `no` uncertainty；已进入 `OPEN-005`，将在 Day 14 grounding 评测中处理。
