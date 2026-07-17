from pathlib import Path

from app.domain import (
    DiaryDraftOutput,
    DiaryParagraphDraft,
    EventCreate,
    EventExtractionOutput,
    EventRecord,
    MemoryAnswerDraft,
)
from app.prompts import DiaryWritingPrompt, EventExtractionPrompt, MemoryAnswerPrompt
from app.providers.base import (
    DiaryGenerationResult,
    EventAssetInput,
    EventExtractionResult,
    GenerationResult,
    MemoryAnswerResult,
    MemoryContextInput,
)
from app.schemas import Citation, VisualAnswer


class MockClient:
    provider_name = "mock"

    def __init__(self, model_id: str = "mock-minicpm-v") -> None:
        self.model_id = model_id

    async def answer(self, question: str, assets: list[tuple[str, Path]]) -> GenerationResult:
        citations = [
            Citation(asset_id=asset_id, evidence=f"已读取素材 {asset_id}") for asset_id, _ in assets
        ]
        answer = VisualAnswer(
            answer=f"Mock 回答：{question}",
            confidence="medium",
            citations=citations,
            uncertainty="Mock 模式不执行真实视觉理解。",
        )
        return GenerationResult(
            answer=answer, input_tokens=0, output_tokens=0, estimated_cost_usd=0
        )

    async def extract_events(
        self, assets: list[EventAssetInput], prompt: EventExtractionPrompt
    ) -> EventExtractionResult:
        source_ids = [asset.asset_id for asset in assets]
        output = EventExtractionOutput(
            events=[
                EventCreate(
                    source_ids=source_ids,
                    activity="整理上传的多张素材",
                    visible_facts=[f"本次输入包含 {len(assets)} 张可读取素材"],
                    uncertain_claims=["Mock 模式不执行真实视觉理解"],
                    tags=["mock", "多图素材"],
                    confidence=0,
                )
            ],
            insufficient_evidence=False,
            uncertainty=f"Mock 模式使用 {prompt.version}，结果仅用于流程测试。",
        )
        return EventExtractionResult(
            output=output, input_tokens=0, output_tokens=0, estimated_cost_usd=0
        )

    async def write_diary(
        self,
        events: list[EventRecord],
        user_input: str | None,
        prompt: DiaryWritingPrompt,
    ) -> DiaryGenerationResult:
        prefixes = {
            "natural": "今天，我记录了",
            "detailed": "今天，我记录了",
            "minimal": "复盘：",
            "english": "Today I recorded: ",
        }
        suffix = f" 用户补充：{user_input}" if user_input else ""
        paragraphs = [
            DiaryParagraphDraft(
                text=f"{prefixes[prompt.style]}{event.activity}。{suffix}".strip(),
                event_refs=[position],
            )
            for position, event in enumerate(events, start=1)
        ]
        output = DiaryDraftOutput(
            title={
                "natural": "今日记录",
                "detailed": "详细记录",
                "minimal": "今日复盘",
                "english": "Today's Memory",
            }[prompt.style],
            paragraphs=paragraphs,
            conflicts=[],
        )
        return DiaryGenerationResult(
            output=output,
            input_tokens=0,
            output_tokens=0,
            estimated_cost_usd=0,
        )

    async def answer_memory(
        self,
        question: str,
        contexts: list[MemoryContextInput],
        prompt: MemoryAnswerPrompt,
    ) -> MemoryAnswerResult:
        first = contexts[0]
        return MemoryAnswerResult(
            output=MemoryAnswerDraft(
                answer=f"根据历史记录：{first.event.activity}",
                confidence="medium",
                event_refs=[first.event_ref],
                insufficient_evidence=False,
                uncertainty=f"Mock 模式使用 {prompt.version} 回答：{question}",
            ),
            input_tokens=0,
            output_tokens=0,
            estimated_cost_usd=0,
        )

    async def healthcheck(self) -> None:
        return None
