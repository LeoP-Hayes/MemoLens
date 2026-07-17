from app.prompts.diary_english_v1 import REPAIR_PROMPT as REPAIR_PROMPT_V1
from app.prompts.diary_english_v1 import SYSTEM_PROMPT as SYSTEM_PROMPT_V1

SEQUENCE_RULES = """

Sequence-evidence rules: the visible_facts array order is storage order, not event order.
Use first, then, next, after, finally, or equivalent ordering language only when
Event.sequence_edges provides a complete verified order. When uncertain_claims marks order as
unknown, list visible facts
without ordering them and explicitly say that their order cannot be determined. Never fill gaps from
common process knowledge.
"""

SYSTEM_PROMPT = SYSTEM_PROMPT_V1 + SEQUENCE_RULES
REPAIR_PROMPT = REPAIR_PROMPT_V1 + SEQUENCE_RULES

__all__ = ["REPAIR_PROMPT", "SYSTEM_PROMPT"]
