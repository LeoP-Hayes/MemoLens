from app.prompts.diary_natural_v2 import REPAIR_PROMPT as REPAIR_PROMPT_V2
from app.prompts.diary_natural_v2 import SYSTEM_PROMPT as SYSTEM_PROMPT_V2

DETAIL_RULES = """

详细模式写作合同：正文总长度目标为约 250–450 个汉字，并分为 2–4 个自然段。
每段应围绕不同的、可由 Event 或带归因的 user_input 支持的观察展开；不得为了凑字数
重复同一事实、添加情绪、地点、人物、动机或因果。若可确认的信息不足以支撑目标长度，
宁可简短并明确证据边界，也不得编造。每个输入 Event 仍必须至少被一个段落引用。
"""

SYSTEM_PROMPT = SYSTEM_PROMPT_V2 + DETAIL_RULES
REPAIR_PROMPT = REPAIR_PROMPT_V2 + DETAIL_RULES

__all__ = ["REPAIR_PROMPT", "SYSTEM_PROMPT"]
