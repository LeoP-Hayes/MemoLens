# Day 13：历史记忆问答、引用与拒答

> 状态：Day 13 已完成；自动化、真实 grounded answer 与拒答验收通过
> API：`POST /api/v1/memory/answer`
> Prompt：`memory_answer_v2`

## 主链路

```text
自然语言问题
  -> 解析日期、单用户主体和媒体类型
  -> Day 12 FTS5/vector/RRF 检索
  -> 词法证据门控
  -> retrieved_memories + short event_ref
  -> text-only answer model
  -> deterministic Event/Asset/Diary citation mapping
  -> answer audit
```

回答模型不读取图片，不接收整个数据库，也不能生成真实 ID。它只看到通过检索和门控的候选 Event、可检索文本、Diary ID 和从 1 开始的短 `event_ref`。

Event 上下文明确排除数据库 `id/created_at/updated_at`。经历时间只能来自 Event `start_time/end_time` 或 searchable text 中由 Asset EXIF 推导的“时间/结束时间”，避免把入库时间误写成事件发生时间。

## 问题过滤解析

当前 parser 支持：

- `YYYY-MM-DD` 和 `YYYY年M月D日`。
- 两个显式日期组成的包含式日期范围。
- `今天`、`昨天`，默认时区为 `Asia/Shanghai`。
- `我/我的/本人` 映射为单用户 MVP 的 `subject=self`。
- `照片/图片/截图`、`视频/录像`、`文档/PDF` 媒体类型。

MemoLens 当前没有多用户账户或人脸身份数据库，因此 `subject=self` 只表达“查询当前唯一用户的数据域”，不等于已经从图片识别出用户本人。

日期范围反向时设置 `date_conflict=true` 并由代码直接拒答。像“我在 2026-07-12 做了什么”这类仅依赖日期过滤的概览问题会转换为稳定的检索查询“活动”。

## 证据门控

当前默认 embedding 是 hashing 词法基线，纯向量候选可能来自哈希碰撞。Day 13 因此增加保守门控：

- 候选必须存在 FTS keyword rank。
- 问题与候选文档至少共享一个多字符 token。
- 只有通过门控的候选才会发送给回答模型。

这会牺牲部分同义词召回，但能避免把未训练的 hashing vector 误当成用户经历。训练型 semantic embedding 上线后，应通过固定评测重新设定门控规则。

## 请求与响应

```json
{
  "question": "我在2026-07-12什么时候练习了咖啡？",
  "top_k": 5
}
```

成功响应：

```json
{
  "answer": "上午练习了手冲咖啡。",
  "confidence": "high",
  "insufficient_evidence": false,
  "uncertainty": null,
  "citations": [
    {
      "event_id": "evt_...",
      "source_ids": ["asset_..."],
      "diary_ids": ["diary_..."],
      "paragraph_ids": ["paragraph_..."],
      "event_time": "2026-07-12T09:00:00Z",
      "evidence": ["将热水倒入咖啡粉", "上午练习了手冲咖啡。"]
    }
  ],
  "parsed_filters": {
    "subject": "self",
    "start_time": "2026-07-12T00:00:00+08:00",
    "end_time": "2026-07-12T23:59:59.999999+08:00",
    "media_types": [],
    "date_conflict": false
  },
  "retrieval_query": "练习了咖啡",
  "candidate_event_ids": ["evt_..."],
  "provider": "minicpm_v",
  "model": "MiniCPM-o-4.5",
  "prompt_version": "memory_answer_v2",
  "latency_ms": 500.0
}
```

## 拒答边界

以下情况由代码或模型明确拒答：

- 开始日期晚于结束日期：代码拒答，不检索、不调用模型。
- 日期/媒体过滤后没有候选：代码拒答，不调用模型。
- 只有未通过词法门控的 vector 候选：代码拒答。
- 有候选，但上下文没有直接支持问题：模型返回 `insufficient_evidence=true`、空 `event_refs` 和 uncertainty。
- 模型生成输入外 `event_ref`：修复一次，仍非法返回稳定 `invalid_model_citation`。
- answer 使用“无法判断/证据不足”等拒答语言却返回 `insufficient_evidence=false` 或非空引用：触发一次修复，仍须保持结构与语言一致。
- 多图 Event 已标记顺序未知时，回答不得把 visible facts 包装成编号步骤；两次模型输出都违规时，程序只用已引用 Event 的 visible facts 生成无序事实回答并明确顺序未知。
- 心情、感受、情绪、意图等主观状态不在当前结构化证据合同内，Service 在检索和 Provider 调用前确定性拒答。
- 查询先去除“是否已经、看了、什么步骤”等问句填充词，再要求“电影、饮品”等语义锚点命中候选；只命中“已经”等泛词不能进入回答上下文。
- 程序性问题若已有带动作证据的候选，只保留含“倒入、压实、萃取、研磨”等 visible facts 的 Event，菜单和成品饮品对象场景不会冒充制作步骤。

拒答响应始终没有 citations，不把候选本身伪装成最终证据。

## 引用映射

模型输出仅包含整数 `event_refs`。Service 确定性生成：

- Event ID。
- Event 全部 Asset ID。
- 引用该 Event 的 Diary ID 和 Paragraph ID。
- Event 显式时间或 Asset EXIF 回退时间。
- Event visible facts 和相关 Diary 段落原文。

引用必须是模型最终选择的检索候选子集。v2 已对拒答状态和无顺序证据回答增加确定性校验；Day 14 v7 完整人工评测中 25/25 citation 正确、49 条 claim 无 unsupported，但尚未自动证明任意新问题的自然语言 claim 都能逐句对齐 evidence，`OPEN-008` 继续跟踪结构化 claim-to-evidence。

## schema migration v4 与审计

`memory_answer_runs` 保存：

- 原问题和实际 retrieval query。
- 解析后的过滤条件。
- 检索候选 Event ID。
- 最终引用 Event ID。
- `answered/refused/failed` 状态。
- 总延迟和稳定错误码。

不保存图片、模型原始回答或 API Key。成功模型调用仍进入已有 `model_calls` usage 记录。

## 自动化验收

- 日期、今天/昨天、主体和媒体类型解析。
- 反向日期范围直接拒答且不调用模型。
- 空检索和 video/image 不匹配直接拒答。
- 成功回答映射 Event、Asset、Diary、Paragraph 和时间引用。
- 模型可对“候选存在但证据不足”的问题继续拒答。
- 未知 `event_ref` 修复一次，token usage 累计。
- 模型 payload 不包含 `image_url`。
- Provider timeout 稳定映射并记录失败审计。
- 结构失败只记录 finish reason、token、内容长度/类型和字段路径/错误类型；具体错误会进入一次 repair prompt，但日志不保存模型原文。
- 主观状态问题在模型前拒答；查询锚点排除无关电影回答；程序性动作门槛排除只有菜单/饮品对象的场景。

## 真实 Provider 验收进度

- 无证据问题：通过。询问是否发射过火箭时约 8 ms 由代码拒答，citations 为空，未调用模型；vector 候选只作为审计候选，不进入回答上下文。
- 日期冲突：通过。反向日期范围约 0.13 ms 直接拒答，`date_conflict=true`、候选和引用均为空。
- 可回答问题：通过。首次回答错误使用 Event `created_at` 作为经历开始时间；移除存储元数据并强化时间合同后，真实回归正确回答 EXIF 时间 `09:56:33`，从两个检索候选中只引用支持答案的综合 Event，返回五个 Asset、四个 Diary/Paragraph，延迟约 854 ms。`ISSUE-20260712-006` 已解决。

Day 14 补充路径均通过：`ANS-001` 只引用拿铁 Event、列出可见动作并明确顺序未知；`ANS-003` 主观状态问题由代码拒答且零引用；`ANS-004` 的电影锚点没有命中任何经历，代码拒答且零引用。回答使用“你”是因为问题被解析为当前单用户数据域的 `subject=self`；这不表示系统已经通过照片识别人脸身份。
