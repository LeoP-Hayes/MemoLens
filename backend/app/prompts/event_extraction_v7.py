from app.prompts.event_extraction_v6 import (
    GROUNDED_FALLBACK_PROMPT as GROUNDED_FALLBACK_PROMPT_V6,
)
from app.prompts.event_extraction_v6 import REPAIR_PROMPT as REPAIR_PROMPT_V6
from app.prompts.event_extraction_v6 import SYSTEM_PROMPT as SYSTEM_PROMPT_V6

SEQUENCE_SCHEMA = """      "sequence_edges": [
        {
          "before_source_id": "src_1",
          "after_source_id": "src_2",
          "basis": "captured_at | visual_state_transition",
          "evidence": "支持该先后关系的时间或画面状态变化"
        }
      ],
"""

SEQUENCE_RULES = """

Day 14 结构化顺序证据规则：
1. 每个 Event 必须包含 sequence_edges 数组；没有可靠顺序证据时输出 []。
2. edge 两端必须是该 Event source_ids 中不同的 source_ref，且所有 edge 不得形成环。
3. basis 只能是 captured_at 或 visual_state_transition。输入位置、文件名、常见制作流程和模型常识
   都不是顺序证据。
4. captured_at 只有在两张素材都有明确且不同的时间时可用；evidence 写出两个时间。
5. visual_state_transition 只有在画面状态本身直接支持前后时可用；evidence 必须描述前态和后态。
6. sequence_edges 可以只表达局部顺序。没有覆盖的素材之间仍保持未知，不得补成完整流程。
7. visual_state_transition 的 evidence 必须明确比较“前一画面”和“后一画面”中“同一对象”的状态，
   并说明后一状态如何包含、延续或改变前一状态。只写“步骤 A 后进行步骤 B”会被视为流程常识并删除。
"""

SYSTEM_PROMPT = (
    SYSTEM_PROMPT_V6.replace(
        '      "uncertain_claims": ["合理但不能确认的推测"],\n',
        '      "uncertain_claims": ["合理但不能确认的推测"],\n' + SEQUENCE_SCHEMA,
    )
    + SEQUENCE_RULES
)
REPAIR_PROMPT = (
    REPAIR_PROMPT_V6
    + """
- sequence_edges：对象数组；每项完整包含 before_source_id、after_source_id、basis、evidence；
  无可靠 captured_at 或直接画面状态转换证据时必须为 []。
"""
    + SEQUENCE_RULES
)
GROUNDED_FALLBACK_PROMPT = (
    GROUNDED_FALLBACK_PROMPT_V6
    + """
本降级路径只提取逐图事实，不推断 sequence_edges；适配层会将顺序证据留空。
"""
)

__all__ = [
    "GROUNDED_FALLBACK_PROMPT",
    "REPAIR_PROMPT",
    "SYSTEM_PROMPT",
]
