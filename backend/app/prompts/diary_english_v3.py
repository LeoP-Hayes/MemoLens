from app.prompts.diary_english_v2 import REPAIR_PROMPT as REPAIR_PROMPT_V2
from app.prompts.diary_english_v2 import SYSTEM_PROMPT as SYSTEM_PROMPT_V2

REFERENCE_RULES = """

Event-reference rules: only the outer events array's event_ref is a valid reference number.
One Event may contain multiple source_ids images, but image count, image position, and source_ids
are never event_refs; do not turn them into 2, 3, 4, or other references. If there is exactly one
input Event, every paragraph and conflict must use event_refs: [1]. Never generate an Event ID or
Asset ID.
"""

SYSTEM_PROMPT = SYSTEM_PROMPT_V2 + REFERENCE_RULES
REPAIR_PROMPT = REPAIR_PROMPT_V2 + REFERENCE_RULES

__all__ = ["REPAIR_PROMPT", "SYSTEM_PROMPT"]
