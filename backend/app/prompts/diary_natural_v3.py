from app.prompts.diary_natural_v2 import REPAIR_PROMPT as REPAIR_PROMPT_V2
from app.prompts.diary_natural_v2 import SYSTEM_PROMPT as SYSTEM_PROMPT_V2

REFERENCE_RULES = """

Event 引用规则：外层 events 数组的 event_ref 才是唯一可用的引用编号。一个 Event 可以含有多张
source_ids 图片，但图片数量、图片位置和 source_ids 都不是 event_ref，绝不能据此写 2、3、4 等编号。
若输入只有一个 Event，每个 paragraph 和 conflict 的 event_refs 必须恰好是 [1]。不得生成 Event ID 或
Asset ID。
"""

SYSTEM_PROMPT = SYSTEM_PROMPT_V2 + REFERENCE_RULES
REPAIR_PROMPT = REPAIR_PROMPT_V2 + REFERENCE_RULES

__all__ = ["REPAIR_PROMPT", "SYSTEM_PROMPT"]
