# Day 11：Diary 生成、重写与编辑

> 状态：Day 11 三风格主链路已完成；post-release 增加 detailed 风格与兼容性修复
> 生成 API：`POST /api/v1/diaries/generate`
> 当前提示词：`diary_natural_v3`、`diary_detailed_v2`、`diary_minimal_v3`、`diary_english_v3`

## 架构边界

Diary 写作只接收已经持久化的 Event JSON 和可选 `user_input`，不加载图片，也不调用视觉问答或 Event 抽取。风格重写从原 Diary 的段落引用恢复 Event，再执行纯文本写作，因此不会重复调用 MiniCPM-V 的视觉链路。

模型只生成段落文本和从 1 开始的短 `event_refs`。Provider 校验引用范围和 Event 覆盖率，Service 再确定性映射为真实 `event_ids`，并从 Event 计算每段的 `source_ids`。模型不负责复制长 Event/Asset ID。

```text
Persisted Event JSON + user_input
          -> text-only writer
          -> paragraph text + event_refs
          -> deterministic reference adapter
          -> persisted Diary + paragraph Event/Asset relations
```

## 四种风格

| style | Prompt | 目标 |
| --- | --- | --- |
| `natural` | `diary_natural_v3` | 克制、连贯的中文第一人称叙事 |
| `detailed` | `diary_detailed_v2` | 约 250–450 个汉字、2–4 段的中文详细记录；证据不足时宁可更短，也不补造内容 |
| `minimal` | `diary_minimal_v3` | 只保留时间、活动和关键事实的中文复盘 |
| `english` | `diary_english_v3` | 简洁、自然的英文日记 |

所有 Prompt 都要求：

- 只能使用 Event JSON 和 `user_input`。
- `visible_facts` 可作为事实；`uncertain_claims` 必须保留不确定语气。
- 每个输入 Event 至少被一个段落引用。
- 用户补充不能静默覆盖视觉事实。
- 输出只包含严格 JSON；结构或引用失败最多修复一次。
- natural/detailed/minimal 正文必须为中文，english 正文必须为英文；结构合法但语言错误也会触发一次修复。
- 兼容部分 OpenAI-compatible Provider：若仅遗漏可选的 `title` 或 `conflicts`，Provider 分别默认 `null` 和 `[]`；`paragraphs`、正文与 `event_refs` 仍是严格必填，不会由本地补造。
- 当模型明确使用零基整数（如唯一 Event 的 `event_refs:[0]`）时，Provider 仅将这一编号约定确定性转换为一基引用；混合、缺失或越界引用仍会拒绝并触发一次修复。
- 若请求只含一个 Event，则所有 `event_refs` 都无歧义地指向该 Event；Provider 会将模型误写的图片序号折叠为 `[1]`，但多 Event 请求绝不采用此规则。
- `visible_facts` 数组顺序不代表事件顺序；只有完整 `sequence_edges` 才允许使用先后词。顺序未知时正文必须明确保留不确定性。
- 模型连续两次输出伪顺序或遗漏顺序不确定性时，Provider 从已引用 Event 生成无序安全段落，不创造新的视觉事实。

## 生成 Diary

```http
POST /api/v1/diaries/generate
```

```json
{
  "event_ids": ["evt_001", "evt_002"],
  "style": "natural",
  "user_input": "这是我第一次练习拉花"
}
```

响应包含持久化后的 `DiaryRecord` 和本次文本模型调用延迟：

```json
{
  "diary": {
    "id": "diary_...",
    "style": "detailed",
    "title": "一次咖啡练习",
    "body": "……",
    "user_input": "这是我第一次练习拉花",
    "prompt_version": "diary_detailed_v2",
    "provider": "minicpm_v",
    "model": "MiniCPM-o-4.5",
    "paragraphs": [
      {
        "id": "paragraph_...",
        "position": 0,
        "text": "……",
        "event_ids": ["evt_001"],
        "source_ids": ["asset_001"]
      }
    ],
    "conflicts": []
  },
  "latency_ms": 1200.0
}
```

## 查询与风格重写

```http
GET /api/v1/diaries/{diary_id}
POST /api/v1/diaries/{diary_id}/rewrite
```

重写请求：

```json
{
  "style": "english",
  "user_input": null
}
```

`user_input=null` 表示复用原 Diary 的用户补充。重写会创建一个新的 Diary ID，原 Diary 保留；新旧版本引用相同的持久化 Event/Asset，不重新分析图片。

## 手动编辑

```http
PATCH /api/v1/diaries/{diary_id}
```

```json
{
  "title": "手动修改的标题",
  "paragraph_texts": ["修改后的第一段。", "修改后的第二段。"]
}
```

MVP 编辑接口只允许修改标题和已有段落文本。段落数量必须保持不变，Event/Asset 引用由服务保留，防止编辑时意外切断证据链。`body` 由段落重新拼接。

## 用户补充与事实冲突

`user_input` 始终作为用户提供的上下文保存，不会写回 Event。若写作模型识别出它与 Event 明确冲突，必须返回：

```json
{
  "user_claim": "杯中是茶",
  "event_ids": ["evt_001"],
  "explanation": "Event 的可见事实记录杯中是咖啡"
}
```

冲突保存到 Diary 的 `conflicts`，正文必须对用户说法进行归因，原 Event 的 `visible_facts` 不修改。当前边界是 Prompt + 结构化 conflict 合同，尚未实现独立的语义矛盾分类器；漏检率需要在 Day 14 评测。

## 存储迁移

schema migration v2 为 `diaries` 增加 `conflicts_json`，旧 Diary 自动得到空列表。段落继续使用 Day 8 已建立的 `diary_paragraph_events` 和 `diary_paragraph_assets` 多对多关系。

## 自动化验收

- 相同 Event 可生成 natural、detailed、minimal、english 四种版本化风格。
- 生成后可按 ID 查询，段落 Event/Asset 引用完整。
- 风格重写只调用 `write_diary`，视觉 QA 和 Event 抽取调用次数为 0。
- 手动编辑保留引用，段落数变化被稳定拒绝。
- 用户补充冲突独立持久化，原 Event 事实不被覆盖。
- 模型遗漏 Event 时最多修复一次，token usage 累计。
- 文本写作 payload 不包含 `image_url`。
- 结构合法但语言不符合 style 时触发一次修复，并累计两次 usage。
- 无序多图 Event 的伪顺序与缺失顺序不确定性均触发修复；两次违规后生成可引用的安全段落。

## 真实 Provider 验收进度

- natural：通过。真实咖啡 Event 生成 `diary_cbe52773b90649eda348f4089ea9bc8d`，Event/五个 Asset 引用完整，延迟约 481 ms。
- minimal：通过。首次真实响应曾错误复制英文 Event activity；增加语言合同和一次修复后，真实重写返回中文正文、完整 Event/五个 Asset 引用，延迟约 318 ms。
- english：通过。真实重写生成 `diary_2b420117ca934790b23038b2c8cff11a`，英文正文、Prompt 版本和 Event/五个 Asset 引用正确，延迟约 994 ms。

Day 11 的 natural/minimal/english 三种风格均创建独立 Diary ID，并复用同一持久化 Event。正文中的 “The user/用户” 来自上游 Event 身份推断，继续由 `OPEN-005` 跟踪，不作为 Day 11 写作链路已解决能力；detailed 是 post-release 新增的第四种版本化风格。

Day 14 v2 回归补充：natural、minimal、english 均在真实拿铁 Event 上通过。natural/minimal 输出无序可见事实并明确“发生顺序无法确认”；English 安全段落明确说明六张来源的观察顺序不可由证据确定。该策略优先保证 grounding，英文安全降级会牺牲细节丰富度。
