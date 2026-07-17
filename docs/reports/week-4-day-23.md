# Week 4 Day 23：`core_v2` 配额与可复现性验收

## 完成项

- 将 Day 22–23 的四类配额写入运行器合同：15 条多 Event Diary、15 条 OCR/截图入口、10 条 VQA 入口、10 条 grounding/拒答边界。
- 将六类错误分类写入运行器合同：漏检、误识别、无依据推断、错误引用、时间错误、拒答失败；缺少任一类别或新增未登记类别都会拒绝 fixture。
- 保持 `synthetic/generated` 为唯一允许来源，拒绝 private/manual-review fixture；继续由冻结清单校验 50 条数量和 fixture SHA-256。
- 新增 `eval/verify_core_v2_reproducibility.py`，运行两次隔离 SQLite/TestClient 评测并比较归一化快照。
- 将纯色 JPEG 占位替换为 `diary_scene_card`、`ocr_text_card`、`vqa_scene_card`、`grounding_boundary_card` 四类脚本再生卡片；卡片只包含固定英文标识、序号和 `NO PRIVATE DATA`，并通过 JPEG 格式、`640×360` 尺寸、确定性字节和空 EXIF 校验。

## 结果

```bash
.venv/bin/python eval/verify_core_v2_reproducibility.py
```

输出：`fixture_count=50`、`privacy=synthetic_public_only`、`status=passed`，稳定合同快照 SHA-256 为：

```text
85691d5838c57b3ce6acd1a6dd3eaf171befb1b8d67f0218bf8f4e1cda4a5394
```

首次比较失败只因端到端 `latency_ms` 与 usage 中 `average_latency_ms` 随宿主机调度变化。复现检查已明确排除这两个性能观测字段，仍保留 fixture、状态、断言、错误类别、cache/usage 计数和汇总合同；这样既不把性能波动伪装成结果漂移，也不会隐藏合同变化。

## 边界

本次完成的是公开合成的流程合同、配额、数据来源与版本冻结验收。OCR/截图卡片用于验证公开输入形态、上传、引用和拒答合同，不增加真实 OCR 准确率结论；真实视觉/OCR/grounding 质量继续只来自已授权的脱敏人工聚合，或未来获得单独授权后的新评审。
