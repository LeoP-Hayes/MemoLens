from app.prompts.event_extraction_v3 import EVIDENCE_RECHECK_PROMPT
from app.prompts.event_extraction_v3 import REPAIR_PROMPT as REPAIR_PROMPT_V3
from app.prompts.event_extraction_v3 import SYSTEM_PROMPT as SYSTEM_PROMPT_V3

SYSTEM_PROMPT = SYSTEM_PROMPT_V3.replace(
    (
        "每个 Event 至少引用一个本次输入 asset_id；"
        "source_ids 按输入顺序排列，不得重复或引用输入外 ID。"
    ),
    (
        "每个 Event 至少引用一个本次输入 source_ref；"
        "source_ids 中只写 src_1、src_2 等短 source_ref，按输入顺序排列且不得重复。"
    ),
)
SYSTEM_PROMPT += """
本版本使用短引用避免复制长 ID 出错。输入会为每张图片提供唯一 source_ref；
输出 source_ids 必须使用这些 source_ref，例如 ["src_1", "src_2"]，禁止自行缩写或改写。"""

REPAIR_PROMPT = REPAIR_PROMPT_V3.replace(
    "source_ids：非空字符串数组，只能使用本次输入 asset_id，并保持输入顺序；",
    "source_ids：非空字符串数组，只能使用本次输入的 src_1、src_2 等 source_ref，并保持输入顺序；",
)
REPAIR_PROMPT += """
修复输出中的 source_ids 必须逐字复制输入提供的短 source_ref，例如 ["src_1", "src_2"]。"""


__all__ = ["EVIDENCE_RECHECK_PROMPT", "REPAIR_PROMPT", "SYSTEM_PROMPT"]
