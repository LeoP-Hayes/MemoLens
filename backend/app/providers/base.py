from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from app.domain import (
    DiaryDraftOutput,
    EventExtractionOutput,
    EventRecord,
    MemoryAnswerDraft,
)
from app.prompts import DiaryWritingPrompt, EventExtractionPrompt, MemoryAnswerPrompt
from app.schemas import VisualAnswer


@dataclass(slots=True)
class GenerationResult:
    answer: VisualAnswer
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None


@dataclass(frozen=True, slots=True)
class EventAssetInput:
    asset_id: str
    path: Path
    position: int
    captured_at: datetime | None


@dataclass(slots=True)
class EventExtractionResult:
    output: EventExtractionOutput
    extraction_strategy: str = "direct_event"
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None


@dataclass(slots=True)
class DiaryGenerationResult:
    output: DiaryDraftOutput
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None


@dataclass(frozen=True, slots=True)
class MemoryContextInput:
    event_ref: int
    event: EventRecord
    searchable_text: str
    diary_ids: list[str]


@dataclass(slots=True)
class MemoryAnswerResult:
    output: MemoryAnswerDraft
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None


class MultimodalModelClient(Protocol):
    provider_name: str
    model_id: str

    async def answer(self, question: str, assets: list[tuple[str, Path]]) -> GenerationResult: ...

    async def extract_events(
        self, assets: list[EventAssetInput], prompt: EventExtractionPrompt
    ) -> EventExtractionResult: ...

    async def write_diary(
        self,
        events: list[EventRecord],
        user_input: str | None,
        prompt: DiaryWritingPrompt,
    ) -> DiaryGenerationResult: ...

    async def answer_memory(
        self,
        question: str,
        contexts: list[MemoryContextInput],
        prompt: MemoryAnswerPrompt,
    ) -> MemoryAnswerResult: ...

    async def healthcheck(self) -> None: ...
