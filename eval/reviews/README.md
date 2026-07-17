# 私有人工审核目录

`private/` 由 `.gitignore` 排除。真实 Provider 的回答、引用和人工 grounding verdict
只能写入该目录，不能提交、公开展示或复制进报告。

运行 `eval/run_real_core_eval.py --private-review-output ...` 时，运行器会在这里生成
JSONL：仅含 API 响应文字、引用、fixture ID、脱敏运行元数据和待填写的审核字段；不含
图片、请求 payload、提示词或 API Key。每次运行请使用一个新文件名，运行器拒绝覆盖既有
私有审核记录。

运行器每完成一条 case 都会原子写入 checkpoint。若文件头的 `complete` 为 `false`，表示
上游或运行通道在整批完成前中断；保留已完成审核记录，为剩余 case 使用一个新的输出文件
重跑，不要把 checkpoint 当成完整批次指标。

同一 fixture 若经过独立复测才通过，不要改写原始运行 checkpoint。应在 `private/` 新建一个
只含 `fixture_id`、来源文件名和 `manual_review` 的合并人工标注 JSONL，并把它作为该批指标
的唯一人工结论来源；这样既保留每次真实运行的审计轨迹，也避免重复 case 被重复计数。

人工审核时按 `../annotations/ground-truth-v1.md` 填写：

- `grounding_verdict`: `supported` / `partially_supported` / `unsupported` / `not_applicable`
- `citation_verdict`: `correct` / `incorrect` / `not_applicable`
- `claim_reviews`: 每条可核对 claim 的支持结论与对应 asset/event ID
- `review_status`: 完成后由 `pending` 改为 `reviewed`

私有审核结果只能以聚合、脱敏指标进入公开文档，例如“8 条中 6 条 supported”；不能公开
回答正文、OCR 转写、聊天内容、人脸图片或任何可重新识别信息。
