# Day 10：Event 时间线、去重与证据映射

> 状态：Day 10 已完成
> API：`POST /api/v1/events/timeline`
> 输入：已经持久化且不重复的 Event ID

## 设计边界

Timeline 层只读取 Day 9 已持久化的 Event 和关联 Asset，不再次调用视觉模型，也不覆盖原始 Event。时间线中的合并项携带全部原始 `event_ids` 和 `source_ids`，因此后续 Diary 生成仍能回到原始事件和素材。

## 请求

```json
{
  "event_ids": ["evt_001", "evt_002", "evt_003"]
}
```

- 数量限制为 1～100。
- Event ID 必须唯一且已经存在。
- 请求顺序只作为稳定 fallback；有可靠时间时按时间排序。

## 时间排序

每个时间线项暴露 `timeline_time` 和 `time_status`：

| `time_status` | 时间来源 |
| --- | --- |
| `event_time` | Event 自身的 `start_time` |
| `asset_exif` | Event 无时间，使用关联 Asset 最早的 `captured_at` |
| `mixed` | 合并项包含不同时间来源 |
| `unknown` | Event 和关联 Asset 均无可用时间 |

排序规则：

1. Event `start_time` 优先于 Asset EXIF 时间。
2. 有时间项按绝对时间升序排列，跨午夜不分组、不重置。
3. 无时间项排在有时间项之后，按关联素材最早 `created_at` 保持上传顺序。
4. 上传时间相同则使用请求中的 Event 顺序作为最终稳定键。
5. 无时区的 EXIF 时间仅用于顺序比较，MVP 中按 UTC 形式归一化；它不等于已经推断出真实时区。

## 可解释去重规则

默认时间窗口为 30 分钟。活动与事实使用确定性的 token Jaccard；相同标签提供 `0.2` 加分，但标签本身不能触发合并，避免 `coffee` 等宽泛标签覆盖活动冲突。

满足以下任一条件才合并：

- 共享至少一个 Asset，且语义相似度不低于 `0.25`。
- 时间距离不超过 30 分钟，且语义相似度不低于 `0.55`。

双方都有 `place_text` 且地点不同时不合并。仅共享素材但活动、事实和标签明显不相关时也不合并，避免错误描述互相污染。

输出的 `merge_reasons` 会保存实际触发信号，例如：

```json
[
  "shared_assets:asset_001",
  "semantic_similarity:0.67",
  "time_distance_seconds:600"
]
```

## 合并策略

- `event_ids`、`source_ids`、人物、事实、推测和标签按首次出现顺序取并集。
- activity 选择置信度较高的原始描述；置信度相同时选择信息更完整的描述。
- confidence 取参与合并 Event 的最小值，保持保守。
- start time 取最早值，end time 取已有 end time 的最晚值。
- 原始 Event 和 `event_assets` 多对多记录不修改、不删除。

## 响应示例

```json
{
  "events": [
    {
      "event_ids": ["evt_001", "evt_002"],
      "source_ids": ["asset_001", "asset_002"],
      "timeline_time": "2026-07-12T09:00:00Z",
      "time_status": "asset_exif",
      "activity": "Pouring milk into coffee",
      "visible_facts": ["Milk is being poured", "A coffee cup is visible"],
      "merge_reasons": [
        "time_window_seconds:1800",
        "semantic_similarity:1.00",
        "time_distance_seconds:600"
      ]
    }
  ],
  "input_event_count": 2,
  "output_event_count": 1,
  "merge_count": 1
}
```

示例省略了部分可选和普通 Event 字段；实际响应以 OpenAPI schema 为准。

## 验收覆盖

- 跨午夜 EXIF 时间稳定排序。
- 缺失 EXIF 时按素材上传顺序排列并标记 `unknown`。
- Event 显式时间优先于 Asset EXIF。
- 重复图片经 SHA-256 得到同一 Asset ID 后，重复 Event 可解释合并。
- 无共享素材但时间接近、语义相似的连续步骤可以合并。
- 共享素材但描述冲突时不合并。
- 未知 Event 返回稳定 `event_not_found`，重复 Event ID 在请求校验阶段拒绝。

## 真实 API 冒烟验收

2026-07-12 使用已持久化 Event `evt_87703b8cd0f347189949b0e31e6dbe92` 调用本地 Docker API：

- HTTP 请求成功并返回 1 个时间线项。
- `timeline_time=2026-07-12T09:57:22`，`time_status=asset_exif`，证明 Event 无显式时间时成功回退到关联 Asset EXIF。
- 原始 `event_ids/source_ids` 完整保留。
- 单 Event 输入得到 `input_event_count=1`、`output_event_count=1`、`merge_count=0` 和空 `merge_reasons`，符合合同。
- EXIF 原值未携带时区，所以响应也没有 `Z` 或 offset；当前只用于同一设备素材的稳定顺序，不声称已经推断真实时区。

随后将新旧两次真实咖啡抽取得到的 Event `evt_40a4cb42acb2439b889718fab245d9db` 和 `evt_87703b8cd0f347189949b0e31e6dbe92` 一起提交：

- `input_event_count=2`、`output_event_count=1`、`merge_count=1`。
- 合并结果保留两个原始 Event ID 和五个 Asset ID，事实列表取有序并集。
- `merge_reasons` 为共享素材 `asset_62c9d4ad68a440f28e9a8da9990c906e`、语义相似度 `0.88` 和时间距离 `49` 秒。
- `confidence=0.9`，符合取参与 Event 最低置信度的规则。

至此，真实容器中的读取、EXIF 时间映射、响应序列化、多 Event 去重、证据并集和可解释原因均已通过。模型抽取阶段曾出现约 98.7 秒等待，该性能问题登记为 `OPEN-006`，不在 Day 10 改动同步架构。
