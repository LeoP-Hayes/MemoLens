from app.prompts.diary_detailed_v1 import DETAIL_RULES
from app.prompts.diary_natural_v3 import REPAIR_PROMPT as REPAIR_PROMPT_V3
from app.prompts.diary_natural_v3 import SYSTEM_PROMPT as SYSTEM_PROMPT_V3

SYSTEM_PROMPT = SYSTEM_PROMPT_V3 + DETAIL_RULES
REPAIR_PROMPT = REPAIR_PROMPT_V3 + DETAIL_RULES

__all__ = ["REPAIR_PROMPT", "SYSTEM_PROMPT"]
