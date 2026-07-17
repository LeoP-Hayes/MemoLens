from app.prompts.event_extraction_v2 import REPAIR_PROMPT as REPAIR_PROMPT_V2
from app.prompts.event_extraction_v2 import SYSTEM_PROMPT

EVIDENCE_RECHECK_PROMPT = """上一次输出在结构上合法，但返回了 insufficient_evidence=true。
请进行一次独立的证据重检，不要仅因为无法确认多张图片属于同一事件就拒绝。

逐张重新观察输入图片：
1. 只要能够识别出物体、人物动作、设备操作、食物制作或其他可描述场景，就必须生成 Event。
2. 多张图片呈现相同环境中的连续步骤时，优先合并为一个 Event，并按输入顺序引用相关 source_ids。
3. 无法确认连续关系时，为各张可辨认图片分别生成简洁 Event；不得因此返回证据不足。
4. 不得编造用户身份、时间、地点、因果关系或未直接可见的经历。
5. 只有每张图片都不可辨认，或完全无法描述任何物体、动作和场景时，才维持
   events=[]、insufficient_evidence=true。

只输出符合原 Event 合同的完整 JSON 对象，不要输出分析、Markdown 或解释文字。"""

REPAIR_PROMPT = (
    REPAIR_PROMPT_V2
    + """

修复时还必须重新检查证据充分性：
- 逐张重新观察输入图片；只要能识别物体、动作、设备操作或可描述场景，就必须生成 Event；
- 无法确认多图连续关系时分别生成简洁 Event，不得用 insufficient_evidence 代替；
- 只有每张图都不可辨认、无法描述任何物体/动作/场景时，才允许保持空 events。"""
)


__all__ = ["EVIDENCE_RECHECK_PROMPT", "REPAIR_PROMPT", "SYSTEM_PROMPT"]
