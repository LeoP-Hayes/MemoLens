import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from datetime import time as datetime_time
from zoneinfo import ZoneInfo

from app.config import Settings
from app.db import Database, utc_now
from app.errors import AppError, map_provider_error
from app.prompts import get_memory_answer_prompt
from app.providers.base import MemoryContextInput, MultimodalModelClient
from app.retrieval import tokenize_multilingual
from app.schemas import (
    MemoryAnswerCitation,
    MemoryAnswerRequest,
    MemoryAnswerResponse,
    MemoryParsedFilters,
    MemorySearchRequest,
)
from app.services.memory import MemorySearchService

_ISO_DATE = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_CHINESE_DATE = re.compile(r"(?<!\d)(\d{4})年(\d{1,2})月(\d{1,2})日?")
_PROCEDURAL_QUESTION = re.compile(r"步骤|过程|怎么|如何|先后|顺序")
_SUBJECTIVE_QUESTION = re.compile(r"心情|感受|情绪|想法|意图|喜欢|讨厌")
_PROCEDURAL_EVIDENCE = re.compile(
    r"倒入|倒进|放入|加入|填入|压平|压实|研磨|磨咖啡|萃取|"
    r"搅拌|切开|切片|煮制|加热|混合|冲泡|组装|安装|取出"
)
_QUERY_FILLER_PHRASES = (
    "是否已经",
    "有没有",
    "是否",
    "已经",
    "看到了",
    "看了",
    "看到",
    "什么步骤",
    "哪些步骤",
    "什么",
    "怎么样",
    "如何",
    "怎么",
    "步骤",
    "过程",
    "时候",
    "是否发生",
    "发生了吗",
    "我",
    "的",
    "时",
    "了",
    "吗",
)


@dataclass(frozen=True, slots=True)
class ParsedMemoryQuestion:
    filters: MemoryParsedFilters
    retrieval_query: str


def _day_bounds(day: datetime, timezone: ZoneInfo) -> tuple[datetime, datetime]:
    local_day = day.astimezone(timezone).date()
    start = datetime.combine(local_day, datetime_time.min, timezone)
    return start, start + timedelta(days=1) - timedelta(microseconds=1)


def _explicit_dates(question: str, timezone: ZoneInfo) -> list[datetime]:
    matches: list[tuple[int, datetime]] = []
    for pattern in (_ISO_DATE, _CHINESE_DATE):
        for match in pattern.finditer(question):
            year, month, day = (int(value) for value in match.groups())
            try:
                parsed = datetime(year, month, day, tzinfo=timezone)
            except ValueError:
                continue
            matches.append((match.start(), parsed))
    matches.sort(key=lambda item: item[0])
    return [value for _, value in matches]


def parse_memory_question(
    question: str, *, now: datetime, timezone_name: str
) -> ParsedMemoryQuestion:
    timezone = ZoneInfo(timezone_name)
    explicit_dates = _explicit_dates(question, timezone)
    start_time: datetime | None = None
    end_time: datetime | None = None
    date_conflict = False
    if len(explicit_dates) >= 2:
        start_time, _ = _day_bounds(explicit_dates[0], timezone)
        _, end_time = _day_bounds(explicit_dates[1], timezone)
        date_conflict = end_time < start_time
    elif explicit_dates:
        start_time, end_time = _day_bounds(explicit_dates[0], timezone)
    elif "昨天" in question:
        start_time, end_time = _day_bounds(now - timedelta(days=1), timezone)
    elif "今天" in question:
        start_time, end_time = _day_bounds(now, timezone)

    media_types = []
    if re.search(r"照片|图片|相片|截图", question):
        media_types.append("image")
    if re.search(r"视频|录像", question):
        media_types.append("video")
    if re.search(r"文档|PDF|文件", question, re.IGNORECASE):
        media_types.append("document")
    subject = "self" if re.search(r"我|我的|本人", question) else None

    retrieval_query = _ISO_DATE.sub(" ", question)
    retrieval_query = _CHINESE_DATE.sub(" ", retrieval_query)
    for phrase in (
        "今天",
        "昨天",
        "我的",
        "我",
        "本人",
        "什么时候",
        "什么时间",
        "都做了什么",
        "做了什么",
        "发生了什么",
        "有哪些活动",
        "记录了什么",
        "请问",
        "照片",
        "图片",
        "相片",
        "截图",
        "视频",
        "录像",
        "文档",
        "文件",
        "PDF",
    ):
        retrieval_query = retrieval_query.replace(phrase, " ")
    retrieval_query = " ".join(retrieval_query.split()).strip("，。！？? ")
    retrieval_query = re.sub(r"^(在|于)\s*", "", retrieval_query)
    if retrieval_query and all(
        token in {"在", "于", "的", "里", "中", "从", "到"} for token in retrieval_query.split()
    ):
        retrieval_query = ""
    if not retrieval_query:
        retrieval_query = "活动" if start_time or media_types else question
    return ParsedMemoryQuestion(
        filters=MemoryParsedFilters(
            subject=subject,
            start_time=start_time,
            end_time=end_time,
            media_types=media_types,
            date_conflict=date_conflict,
        ),
        retrieval_query=retrieval_query,
    )


def _query_anchors(query: str) -> set[str]:
    normalized = query
    for phrase in _QUERY_FILLER_PHRASES:
        normalized = normalized.replace(phrase, " ")
    return {token for token in tokenize_multilingual(normalized) if len(token) > 1}


class MemoryAnswerService:
    def __init__(
        self,
        database: Database,
        provider: MultimodalModelClient,
        settings: Settings,
    ) -> None:
        self.database = database
        self.provider = provider
        self.settings = settings
        self.search_service = MemorySearchService(database, settings)

    def _event_time(self, source_ids: list[str], start_time: datetime | None) -> datetime | None:
        if start_time is not None:
            return start_time
        captured_times = []
        for source_id in source_ids:
            asset = self.database.get_asset(source_id)
            if asset and asset.get("captured_at"):
                captured_times.append(datetime.fromisoformat(asset["captured_at"]))
        if not captured_times:
            return None
        return min(
            captured_times,
            key=lambda value: (
                value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
            ),
        )

    def _citation(self, event_ref: int, contexts: list[MemoryContextInput]) -> MemoryAnswerCitation:
        context = contexts[event_ref - 1]
        diary_evidence = self.database.get_event_diary_evidence(context.event.id)
        return MemoryAnswerCitation(
            event_id=context.event.id,
            source_ids=context.event.source_ids,
            diary_ids=list(dict.fromkeys(item["diary_id"] for item in diary_evidence)),
            paragraph_ids=list(dict.fromkeys(item["paragraph_id"] for item in diary_evidence)),
            event_time=self._event_time(context.event.source_ids, context.event.start_time),
            evidence=[*context.event.visible_facts, *(item["text"] for item in diary_evidence)],
        )

    def _response(
        self,
        *,
        answer: str,
        confidence: str,
        insufficient_evidence: bool,
        uncertainty: str | None,
        citations: list[MemoryAnswerCitation],
        parsed: ParsedMemoryQuestion,
        candidate_event_ids: list[str],
        latency_ms: float,
    ) -> MemoryAnswerResponse:
        return MemoryAnswerResponse(
            answer=answer,
            confidence=confidence,
            insufficient_evidence=insufficient_evidence,
            uncertainty=uncertainty,
            citations=citations,
            parsed_filters=parsed.filters,
            retrieval_query=parsed.retrieval_query,
            candidate_event_ids=candidate_event_ids,
            provider=self.provider.provider_name,
            model=self.provider.model_id,
            prompt_version=get_memory_answer_prompt().version,
            latency_ms=latency_ms,
        )

    def _audit(
        self,
        request: MemoryAnswerRequest,
        parsed: ParsedMemoryQuestion,
        candidate_event_ids: list[str],
        cited_event_ids: list[str],
        status: str,
        latency_ms: float,
        error_code: str | None = None,
    ) -> None:
        self.database.record_memory_answer(
            {
                "question": request.question,
                "retrieval_query": parsed.retrieval_query,
                "parsed_filters": parsed.filters.model_dump(mode="json"),
                "candidate_event_ids": candidate_event_ids,
                "cited_event_ids": cited_event_ids,
                "status": status,
                "latency_ms": latency_ms,
                "error_code": error_code,
            }
        )

    async def answer(self, request: MemoryAnswerRequest) -> MemoryAnswerResponse:
        started = time.perf_counter()
        parsed = parse_memory_question(
            request.question,
            now=datetime.now(UTC),
            timezone_name=self.settings.app_timezone,
        )
        if parsed.filters.date_conflict:
            latency_ms = (time.perf_counter() - started) * 1000
            answer = "问题中的日期范围相互冲突，请确认开始和结束日期。"
            self._audit(request, parsed, [], [], "refused", latency_ms, "date_conflict")
            return self._response(
                answer=answer,
                confidence="low",
                insufficient_evidence=True,
                uncertainty="开始日期晚于结束日期",
                citations=[],
                parsed=parsed,
                candidate_event_ids=[],
                latency_ms=latency_ms,
            )

        if _SUBJECTIVE_QUESTION.search(request.question):
            latency_ms = (time.perf_counter() - started) * 1000
            self._audit(
                request,
                parsed,
                [],
                [],
                "refused",
                latency_ms,
                "subjective_evidence_unsupported",
            )
            return self._response(
                answer="现有结构化记忆不记录可验证的心情、感受或意图，无法回答。",
                confidence="low",
                insufficient_evidence=True,
                uncertainty="当前证据链只支持可见事实，不支持主观状态推断",
                citations=[],
                parsed=parsed,
                candidate_event_ids=[],
                latency_ms=latency_ms,
            )

        search = self.search_service.search(
            MemorySearchRequest(
                query=parsed.retrieval_query,
                top_k=request.top_k,
                start_time=parsed.filters.start_time,
                end_time=parsed.filters.end_time,
                media_types=parsed.filters.media_types,
                use_vector=True,
            )
        )
        query_terms = _query_anchors(parsed.retrieval_query)
        eligible_results = [
            result
            for result in search.results
            if result.keyword_rank is not None
            and (
                not query_terms
                or query_terms.intersection(tokenize_multilingual(result.searchable_text))
            )
        ]
        if _PROCEDURAL_QUESTION.search(request.question):
            action_scores = {
                result.event.id: sum(
                    bool(_PROCEDURAL_EVIDENCE.search(fact)) for fact in result.event.visible_facts
                )
                for result in eligible_results
            }
            if any(action_scores.values()):
                eligible_results = [
                    result for result in eligible_results if action_scores[result.event.id] > 0
                ]
            eligible_results.sort(
                key=lambda result: (
                    -action_scores[result.event.id],
                    -len(result.event.visible_facts),
                    -len(result.event.source_ids),
                )
            )
        candidate_event_ids = [result.event.id for result in search.results]
        if not eligible_results:
            latency_ms = (time.perf_counter() - started) * 1000
            self._audit(
                request,
                parsed,
                candidate_event_ids,
                [],
                "refused",
                latency_ms,
                "no_evidence",
            )
            return self._response(
                answer="现有记忆中没有找到足够证据回答这个问题。",
                confidence="low",
                insufficient_evidence=True,
                uncertainty="检索结果为空或只有未经训练型语义模型确认的向量候选",
                citations=[],
                parsed=parsed,
                candidate_event_ids=candidate_event_ids,
                latency_ms=latency_ms,
            )

        contexts = []
        for event_ref, result in enumerate(eligible_results, start=1):
            diary_evidence = self.database.get_event_diary_evidence(result.event.id)
            contexts.append(
                MemoryContextInput(
                    event_ref=event_ref,
                    event=result.event,
                    searchable_text=result.searchable_text,
                    diary_ids=list(dict.fromkeys(item["diary_id"] for item in diary_evidence)),
                )
            )
        prompt = get_memory_answer_prompt()
        try:
            result = await self.provider.answer_memory(request.question, contexts, prompt)
        except Exception as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            mapped = map_provider_error(exc)
            self._audit(
                request,
                parsed,
                candidate_event_ids,
                [],
                "failed",
                latency_ms,
                mapped.code,
            )
            self._record_failed_model_call(contexts, latency_ms, mapped.code)
            raise mapped from exc

        output = result.output
        if any(event_ref < 1 or event_ref > len(contexts) for event_ref in output.event_refs):
            latency_ms = (time.perf_counter() - started) * 1000
            error = AppError(
                502,
                "invalid_model_citation",
                "模型返回了无效的记忆引用",
                True,
            )
            self._audit(
                request,
                parsed,
                candidate_event_ids,
                [],
                "failed",
                latency_ms,
                error.code,
            )
            self._record_failed_model_call(contexts, latency_ms, error.code)
            raise error
        citations = [self._citation(event_ref, contexts) for event_ref in output.event_refs]
        cited_event_ids = [citation.event_id for citation in citations]
        latency_ms = (time.perf_counter() - started) * 1000
        status = "refused" if output.insufficient_evidence else "answered"
        self._audit(
            request,
            parsed,
            candidate_event_ids,
            cited_event_ids,
            status,
            latency_ms,
        )
        self._record_model_call(contexts, latency_ms, result)
        return self._response(
            answer=output.answer,
            confidence=output.confidence,
            insufficient_evidence=output.insufficient_evidence,
            uncertainty=output.uncertainty,
            citations=citations,
            parsed=parsed,
            candidate_event_ids=candidate_event_ids,
            latency_ms=latency_ms,
        )

    def _record_model_call(self, contexts, latency_ms, result) -> None:
        source_ids = {source_id for context in contexts for source_id in context.event.source_ids}
        estimated_cost = result.estimated_cost_usd
        if estimated_cost is None and result.input_tokens is not None:
            estimated_cost = (
                result.input_tokens * self.settings.model_input_cost_per_million_usd
                + (result.output_tokens or 0) * self.settings.model_output_cost_per_million_usd
            ) / 1_000_000
        self.database.record_call(
            {
                "provider": self.provider.provider_name,
                "model": self.provider.model_id,
                "asset_count": len(source_ids),
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "latency_ms": latency_ms,
                "cache_hit": 0,
                "estimated_cost_usd": estimated_cost,
                "status": "succeeded",
                "error_code": None,
                "created_at": utc_now(),
            }
        )

    def _record_failed_model_call(
        self, contexts: list[MemoryContextInput], latency_ms: float, error_code: str
    ) -> None:
        source_ids = {source_id for context in contexts for source_id in context.event.source_ids}
        self.database.record_call(
            {
                "provider": self.provider.provider_name,
                "model": self.provider.model_id,
                "asset_count": len(source_ids),
                "input_tokens": None,
                "output_tokens": None,
                "latency_ms": latency_ms,
                "cache_hit": 0,
                "estimated_cost_usd": None,
                "status": "failed",
                "error_code": error_code,
                "created_at": utc_now(),
            }
        )
