from app.prompts.diary_minimal_v1 import REPAIR_PROMPT as REPAIR_PROMPT_V1
from app.prompts.diary_minimal_v1 import SYSTEM_PROMPT as SYSTEM_PROMPT_V1

SEQUENCE_RULES = """

顺序证据规则：visible_facts 的数组顺序只是存储顺序，不代表发生顺序。
只有 Event.sequence_edges 给出完整可验证顺序时，才能使用“先、接着、随后、然后、最后、再”等词。
若 uncertain_claims 说明顺序未知，正文只能无序列举可见事实，并明确说明先后无法确认。
不得用常见制作流程补全 sequence_edges 没有支持的顺序。
"""

SYSTEM_PROMPT = SYSTEM_PROMPT_V1 + SEQUENCE_RULES
REPAIR_PROMPT = REPAIR_PROMPT_V1 + SEQUENCE_RULES

__all__ = ["REPAIR_PROMPT", "SYSTEM_PROMPT"]
