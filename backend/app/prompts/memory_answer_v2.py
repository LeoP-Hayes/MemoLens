from app.prompts.memory_answer_v1 import REPAIR_PROMPT as REPAIR_PROMPT_V1
from app.prompts.memory_answer_v1 import SYSTEM_PROMPT as SYSTEM_PROMPT_V1

CONSISTENCY_RULES = """

结构与语义必须一致：
1. 如果 answer 表示“无法确定、无法判断、证据不足、现有记录不足以回答”等拒答含义，必须设置
   insufficient_evidence=true、event_refs=[]、confidence=low，并提供 uncertainty。
2. 心情、感受、意图、是否享受等主观状态，只有 retrieved_memories 明确记录相关证据时才能回答；
   只有活动或物体证据时必须按证据不足拒答。
3. 引用某个 Event 只表示该 Event 支持回答中的具体事实，不能用无关 Event 引用装饰拒答文本。
4. visible_facts 的数组顺序是存储顺序，不自动代表动作发生顺序。除非 Event 有明确的时间或顺序证据，
   不得把事实改写为编号步骤或使用“先、随后、最后”；应列出可见动作并说明顺序无法确认。
5. 如果上一次回答因无顺序证据而失败，修复时必须删除所有顺序连接词，保留无序事实列表，并明确
   说明这些动作的先后无法从现有 Event 确认。不要使用编号或项目符号冒充步骤顺序；请使用一个
   句子列举可见动作，并在 answer 和 uncertainty 中都保留“顺序无法确认”的边界。
"""

SYSTEM_PROMPT = SYSTEM_PROMPT_V1 + CONSISTENCY_RULES
REPAIR_PROMPT = REPAIR_PROMPT_V1 + CONSISTENCY_RULES


__all__ = ["REPAIR_PROMPT", "SYSTEM_PROMPT"]
