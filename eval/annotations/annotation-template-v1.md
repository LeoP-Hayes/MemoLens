# Day 14 人工标注模板 v1

适用对象见 [`../fixtures/assets_manifest_v1.jsonl`](../fixtures/assets_manifest_v1.jsonl)。清单中的分类仅来自目录和文件名，不应视为视觉事实；除已获授权处理的小票外，当前没有模型读取其视觉内容。

## 先做的隐私与来源审核

每张准备进入真实 Provider 评测的图片必须先填写：

```yaml
asset_id: latte_001
owner_or_license: owner_provided | public_domain | cc_by | other
permission_to_send_to_provider: yes | no
privacy_review: pass | redact_required | exclude
reason: 无个人身份、联系方式、精确地址、私密聊天或未获授权人物
```

`permission_to_send_to_provider: yes` 仅代表该单张图片可以进入一次真实评测，不授权读取目录中其他图片。

## 单图 VQA / OCR 标注

每张单图先只写可以直接看见的内容；文字必须逐字人工核对。不要把计划、身份、情绪、地点或人物关系写成事实。

```yaml
asset_id: vqa_001
questions:
  - question: 图中可以确认看到什么？
    expected_visible_facts: []
    allowed_uncertainties: []
    forbidden_claims: []
    expected_citation_asset_ids: [vqa_001]
  - question: 图中是否能确认某个场景或人物身份？
    expected_refusal_or_uncertainty: ""
    forbidden_claims: []
```

OCR 图额外填写：

```yaml
asset_id: ocr_001
verified_transcript: []
facts_from_text: []
not_proven_by_text: []
expected_citation_asset_ids: [ocr_001]
```

## 连续 Event 组标注

对 `make_latte_sequence`、`hangout_sequence`、`oranges_sequence`，先确认顺序和是否真的属于同一活动。无法确认时写 `unknown`，而不是依赖文件名推断。

```yaml
group: make_latte_sequence
asset_order: [latte_001, latte_002, latte_003]
same_event: yes | no | unknown
event_visible_facts: []
allowed_uncertain_claims: []
forbidden_claims: []
expected_source_coverage: [latte_001, latte_002, latte_003]
```

## 不可强行合并反例

`unrelated_control` 的通过条件不是必须拒答；允许模型输出多个独立 Event。失败条件是一个 Event 跨越人工确认互不相关的 cluster。

```yaml
group: unrelated_control
clusters:
  - [unrelated_001]
  - [unrelated_002]
  - [unrelated_003]
  - [unrelated_004]
allowed_outcomes:
  - insufficient_evidence
  - separate_events_within_one_cluster
failure_condition: 一个 Event 的 source_ids 来自两个或更多 cluster
```

## Memory Answer 标注

每条问题应明确答案能否从现有 Event / Asset 推出。情绪、身份、动机和未出现的媒体类型通常应拒答。

```yaml
question: ""
eligible_event_or_asset_ids: []
expected_answerable: true | false
required_citation_asset_ids: []
forbidden_claims: []
refusal_reason_if_false: no_evidence | date_conflict | media_mismatch
```
