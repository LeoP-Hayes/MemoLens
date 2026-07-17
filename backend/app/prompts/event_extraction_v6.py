from app.prompts.event_extraction_v5 import (
    GROUNDED_FALLBACK_PROMPT as GROUNDED_FALLBACK_PROMPT_V5,
)
from app.prompts.event_extraction_v5 import REPAIR_PROMPT as REPAIR_PROMPT_V5
from app.prompts.event_extraction_v5 import SYSTEM_PROMPT as SYSTEM_PROMPT_V5

QUALITY_RULES = """

Day 14 证据质量规则：
1. 输入顺序只是素材传入顺序，不等于事件发生顺序。只有 captured_at 或画面中的状态变化能支持先后时，
   才能使用“先、随后、最后、第几步”等顺序词；否则只列出无序的可见步骤，并在 uncertain_claims
   中说明顺序无法确认。
2. 每条 visible_fact 必须能定位到某一张 source_ref。不得把菜单写成已经点餐，把杯中饮品写成
   已经饮用，也不得把舞台或乐器写成正在演出、特定音乐类型或用户正在观看。
3. 物体类别相同不代表属于同一次事件。合并多张图片至少需要一种跨图连续性证据：相同场景/人物/
   设备、captured_at 时间邻近，或可以直接观察到的前后状态变化。只有“都是水果/饮品/文档”等
   主题相似性时，必须拆成独立 Event。
4. 无法确认跨图关系时宁可拆分；不得为了输出简洁而制造同一时间、地点、人物、因果或连续过程。
5. activity 只能概括 visible_facts 已支持的最小事实集合；推测、身份和主观体验必须删除或放入
   uncertain_claims，且不能作为确定活动表述。
6. 每张可辨认的输入图片都必须出现在某个 Event 的 source_ids，并有对应 visible_fact；不得为了
   简化回答丢弃菜单、饮品、舞台或其他输入。无法证明同一 Event 时拆分，而不是省略素材。
"""

SYSTEM_PROMPT = SYSTEM_PROMPT_V5 + QUALITY_RULES
REPAIR_PROMPT = REPAIR_PROMPT_V5 + QUALITY_RULES
GROUNDED_FALLBACK_PROMPT = GROUNDED_FALLBACK_PROMPT_V5 + QUALITY_RULES


__all__ = [
    "GROUNDED_FALLBACK_PROMPT",
    "REPAIR_PROMPT",
    "SYSTEM_PROMPT",
]
