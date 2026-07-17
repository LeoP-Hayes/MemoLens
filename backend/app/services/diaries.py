import time

from app.config import Settings
from app.db import Database, utc_now
from app.domain import (
    DiaryConflict,
    DiaryCreate,
    DiaryDraftOutput,
    DiaryParagraphCreate,
    DiaryRecord,
    EventRecord,
)
from app.errors import AppError, map_provider_error
from app.prompts import get_diary_writing_prompt
from app.providers.base import MultimodalModelClient
from app.schemas import (
    DiaryEditRequest,
    DiaryGenerateRequest,
    DiaryGenerationResponse,
    DiaryRewriteRequest,
)


def _ordered_unique(groups: list[list[str]]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for value in group:
            if value not in seen:
                seen.add(value)
                result.append(value)
    return result


class DiaryService:
    def __init__(
        self, database: Database, provider: MultimodalModelClient, settings: Settings
    ) -> None:
        self.database = database
        self.provider = provider
        self.settings = settings

    def _load_events(self, event_ids: list[str]) -> list[EventRecord]:
        events: list[EventRecord] = []
        for event_id in event_ids:
            stored = self.database.get_event(event_id)
            if stored is None:
                raise AppError(404, "event_not_found", f"事件不存在：{event_id}", False)
            events.append(EventRecord.model_validate(stored))
        return events

    @staticmethod
    def _validate_refs(refs: list[int], event_count: int) -> None:
        if any(event_ref < 1 or event_ref > event_count for event_ref in refs):
            raise AppError(502, "invalid_model_citation", "模型返回了无效的事件引用", True)

    def _to_diary_create(
        self,
        events: list[EventRecord],
        request: DiaryGenerateRequest,
        output: DiaryDraftOutput,
        prompt_version: str,
    ) -> DiaryCreate:
        paragraphs: list[DiaryParagraphCreate] = []
        covered_refs: set[int] = set()
        for draft in output.paragraphs:
            self._validate_refs(draft.event_refs, len(events))
            covered_refs.update(draft.event_refs)
            referenced_events = [events[event_ref - 1] for event_ref in draft.event_refs]
            paragraphs.append(
                DiaryParagraphCreate(
                    text=draft.text,
                    event_ids=[event.id for event in referenced_events],
                    source_ids=_ordered_unique([event.source_ids for event in referenced_events]),
                )
            )
        if covered_refs != set(range(1, len(events) + 1)):
            raise AppError(502, "invalid_model_citation", "日记遗漏了输入事件", True)

        conflicts: list[DiaryConflict] = []
        for draft in output.conflicts:
            self._validate_refs(draft.event_refs, len(events))
            if request.user_input is None:
                raise AppError(502, "invalid_model_response", "模型生成了无来源的用户冲突", True)
            conflicts.append(
                DiaryConflict(
                    user_claim=draft.user_claim,
                    event_ids=[events[event_ref - 1].id for event_ref in draft.event_refs],
                    explanation=draft.explanation,
                )
            )

        return DiaryCreate(
            style=request.style,
            title=output.title,
            body="\n\n".join(paragraph.text for paragraph in paragraphs),
            user_input=request.user_input,
            prompt_version=prompt_version,
            provider=self.provider.provider_name,
            model=self.provider.model_id,
            paragraphs=paragraphs,
            conflicts=conflicts,
        )

    async def generate(self, request: DiaryGenerateRequest) -> DiaryGenerationResponse:
        events = self._load_events(request.event_ids)
        prompt = get_diary_writing_prompt(request.style.value)
        started = time.perf_counter()
        try:
            result = await self.provider.write_diary(events, request.user_input, prompt)
        except Exception as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            mapped = map_provider_error(exc)
            self._record(events, latency_ms, "failed", mapped.code)
            raise mapped from exc

        try:
            diary = self._to_diary_create(events, request, result.output, prompt.version)
            diary_id = self.database.insert_diary(diary.model_dump(mode="json"))
            stored = self.database.get_diary(diary_id)
            if stored is None:
                raise RuntimeError(f"persisted diary cannot be read: {diary_id}")
        except AppError as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            self._record(events, latency_ms, "failed", exc.code)
            raise
        except Exception as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            self._record(events, latency_ms, "failed", "internal_error")
            raise AppError(
                500,
                "internal_error",
                "日记保存失败，请稍后重试",
                True,
            ) from exc

        latency_ms = (time.perf_counter() - started) * 1000
        estimated_cost = result.estimated_cost_usd
        if estimated_cost is None and result.input_tokens is not None:
            estimated_cost = (
                result.input_tokens * self.settings.model_input_cost_per_million_usd
                + (result.output_tokens or 0) * self.settings.model_output_cost_per_million_usd
            ) / 1_000_000
        self._record(
            events,
            latency_ms,
            "succeeded",
            None,
            result.input_tokens,
            result.output_tokens,
            estimated_cost,
        )
        return DiaryGenerationResponse(
            diary=DiaryRecord.model_validate(stored), latency_ms=latency_ms
        )

    def get(self, diary_id: str) -> DiaryRecord:
        stored = self.database.get_diary(diary_id)
        if stored is None:
            raise AppError(404, "diary_not_found", "日记不存在", False)
        return DiaryRecord.model_validate(stored)

    async def rewrite(self, diary_id: str, request: DiaryRewriteRequest) -> DiaryGenerationResponse:
        diary = self.get(diary_id)
        event_ids = _ordered_unique([paragraph.event_ids for paragraph in diary.paragraphs])
        user_input = request.user_input
        if user_input is None:
            user_input = diary.user_input
        return await self.generate(
            DiaryGenerateRequest(
                event_ids=event_ids,
                style=request.style,
                user_input=user_input,
            )
        )

    def edit(self, diary_id: str, request: DiaryEditRequest) -> DiaryRecord:
        diary = self.get(diary_id)
        title = request.title if "title" in request.model_fields_set else diary.title
        paragraph_texts = request.paragraph_texts
        if paragraph_texts is None:
            paragraph_texts = [paragraph.text for paragraph in diary.paragraphs]
        if len(paragraph_texts) != len(diary.paragraphs):
            raise AppError(
                422,
                "diary_paragraph_count_mismatch",
                "编辑后的段落数量必须与原日记一致",
                False,
            )
        paragraphs = [
            DiaryParagraphCreate(
                text=text,
                event_ids=original.event_ids,
                source_ids=original.source_ids,
            )
            for text, original in zip(paragraph_texts, diary.paragraphs, strict=True)
        ]
        updated = DiaryCreate(
            style=diary.style,
            title=title,
            body="\n\n".join(paragraph.text for paragraph in paragraphs),
            user_input=diary.user_input,
            prompt_version=diary.prompt_version,
            provider=diary.provider,
            model=diary.model,
            paragraphs=paragraphs,
            conflicts=diary.conflicts,
        )
        self.database.update_diary(diary_id, updated.model_dump(mode="json"))
        return self.get(diary_id)

    def _record(
        self,
        events: list[EventRecord],
        latency_ms: float,
        call_status: str,
        error_code: str | None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        estimated_cost_usd: float | None = None,
    ) -> None:
        asset_count = len({source_id for event in events for source_id in event.source_ids})
        self.database.record_call(
            {
                "provider": self.provider.provider_name,
                "model": self.provider.model_id,
                "asset_count": asset_count,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "latency_ms": latency_ms,
                "cache_hit": 0,
                "estimated_cost_usd": estimated_cost_usd,
                "status": call_status,
                "error_code": error_code,
                "created_at": utc_now(),
            }
        )
