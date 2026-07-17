import base64
import json
import logging
import mimetypes
import re
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from app.domain import (
    DiaryDraftOutput,
    DiaryParagraphDraft,
    EventCreate,
    EventExtractionOutput,
    EventRecord,
    EventSequenceEdge,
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
from app.schemas import VisualAnswer
from app.sequence import ORDERING_UNCERTAINTY, add_captured_at_sequence_edges

logger = logging.getLogger(__name__)
MISSING_MODEL_CONFIDENCE = 0.0
MISSING_ANSWER_CONFIDENCE = "low"
EVENT_STRING_LIST_FIELDS = (
    "source_ids",
    "people",
    "visible_facts",
    "uncertain_claims",
    "tags",
)
ANSWER_CONFIDENCE_TO_EVENT = {"high": 0.9, "medium": 0.6, "low": 0.3}
QA_REPAIR_LEAK_PATTERNS = (
    "上一次输出未通过 schema 或引用校验",
    "必须完整提供 answer、confidence、citations、uncertainty",
    "asset_id 必须填写输入中给出的 citation_ref",
)
MEMORY_EXPLICIT_REFUSAL_PATTERNS = (
    re.compile(
        r"^(?:根据|基于)?(?:现有|已有)?(?:信息|证据|记录|记忆)?[，,：:\s]*"
        r"(?:无法|不能|难以)(?:确定|判断|确认|得知|推断|回答)"
    ),
    re.compile(r"^(?:现有|已有)?(?:信息|证据|记录|记忆)?[，,：:\s]*不足以"),
    re.compile(r"^(?:没有|缺少)(?:足够|充分)?(?:信息|证据|记录|记忆)"),
    re.compile(
        r"^(?:based on (?:the )?(?:available|existing) (?:information|evidence),?\s*)?"
        r"(?:i |we )?(?:cannot|can't|am unable to|are unable to) "
        r"(?:determine|tell|confirm|infer|answer)",
        re.IGNORECASE,
    ),
    re.compile(r"^(?:there is|there's|we have) not enough (?:information|evidence)", re.I),
)
OCCURRENCE_STATUS_QUESTION = re.compile(
    r"(?:是否|能否|可否|有没有|哪些.{0,12})(?:已经|已)?发生|"
    r"(?:已经|已)?发生(?:过)?(?:吗|了没有|与否|状态)?"
)
OCCURRENCE_UNCERTAINTY_MARKERS = (
    "无法确认",
    "不能确认",
    "无法判断",
    "不能判断",
    "无法仅凭",
    "不能仅凭",
    "不确定是否",
    "未能确认",
)
UNSUPPORTED_ACTIVITY_TERMS = (
    "点餐",
    "点单",
    "饮酒",
    "饮用",
    "喝酒",
    "观看",
    "欣赏",
    "享受",
    "演出",
    "表演",
    "现场音乐",
    "工作",
    "学习",
    "购买",
    "消费",
    "聚会",
    "约会",
    "庆祝",
    "旅行",
    "参观",
)
TOPIC_AGGREGATION_TERMS = ("展示", "合集", "集合", "不同状态", "系列", "对比")
MEMORY_SEQUENCE_MARKERS = re.compile(
    r"首先|接着|随后|然后|最后|第[一二三四五六七八九十\d]+步|"
    r"(?:^|[，。；,\s])先(?!后)|"
    r"(?:^|[，。；,\s])再(?:将|加入|倒入|进行|把)|"
    r"(?:^|\n)\s*\d+[.、)]\s*|"
    r"\b(?:first|then|next|after|finally)\b",
    re.IGNORECASE | re.MULTILINE,
)
DIARY_SEQUENCE_UNCERTAINTY = re.compile(
    r"(?:顺序|先后).{0,10}(?:无法|不能|未知|不确定)|"
    r"(?:无法|不能).{0,10}(?:确认|判断).{0,10}(?:顺序|先后)|"
    r"order.{0,20}(?:cannot|can't|unknown|uncertain)",
    re.IGNORECASE,
)
ORDER_CERTAINTY_CLAUSE = re.compile(
    r"(?:仅|只)?(?:能|可|可以)(?:确定|确认|判断).{0,30}"
    r"(?:之前|之后|先于|晚于|早于|先出现|后出现)"
)
VISUAL_EDGE_PRIOR_STATE = re.compile(r"前一|此前|原先|初始|before|previous", re.I)
VISUAL_EDGE_LATER_STATE = re.compile(r"后一|之后|随后|已经|变为|after|later", re.I)
VISUAL_EDGE_SAME_OBJECT = re.compile(r"同一|相同|same", re.I)
VISUAL_EDGE_STATE_CHANGE = re.compile(r"包含|装有|仍|增加|减少|变为|由.+变|contains|still", re.I)

SYSTEM_PROMPT = """你是 MemoLens 的视觉问答模块。只能依据所给图片回答。
输出严格 JSON，禁止 Markdown 代码块。结构必须完全符合：
{
  "answer": "回答文本",
  "confidence": "high | medium | low",
  "citations": [
    {"asset_id": "src_1", "evidence": "该素材中可见的具体证据"}
  ],
  "uncertainty": "不确定之处，没有则为 null"
}
citations 必须是对象数组，不能是字符串数组。每张输入图片会提供一个
citation_ref（例如 src_1）；asset_id 必须填写对应的 citation_ref，不能猜写长 UUID。
日历、待办和聊天中的内容只能证明“画面记录了计划或沟通”。除非文字明确写明完成状态，
不得断言计划已经发生、尚未发生或一定会发生；聊天界面时间默认只是消息显示时间，
不能自动当成约定时间。聊天气泡内的独立数字串属于消息正文，必须按画面原样保留；
例如“1019”不得擅自改写为界面时间“10:19”，也不得猜测它的含义。
人物情绪、意图、身份和关系没有直接证据时也不得推断。
证据不足时明确说不知道并使用 low confidence，不得猜测。"""


class ProviderResponseError(RuntimeError):
    pass


class InvalidModelResponseError(ProviderResponseError):
    def __init__(
        self,
        message: str,
        *,
        validation_errors: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.validation_errors = validation_errors or []


class InvalidModelCitationError(ProviderResponseError):
    def __init__(
        self,
        message: str,
        *,
        validation_errors: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.validation_errors = validation_errors or []


class ProviderModelUnavailableError(ProviderResponseError):
    pass


def _has_unique_total_sequence(event: EventCreate | EventRecord) -> bool:
    if len(event.source_ids) <= 1:
        return True
    adjacency = {source_id: set() for source_id in event.source_ids}
    indegree = {source_id: 0 for source_id in event.source_ids}
    for edge in event.sequence_edges:
        if edge.after_source_id not in adjacency[edge.before_source_id]:
            adjacency[edge.before_source_id].add(edge.after_source_id)
            indegree[edge.after_source_id] += 1
    available = [source_id for source_id in event.source_ids if indegree[source_id] == 0]
    visited = 0
    while available:
        if len(available) != 1:
            return False
        current = available.pop()
        visited += 1
        for successor in adjacency[current]:
            indegree[successor] -= 1
            if indegree[successor] == 0:
                available.append(successor)
    return visited == len(event.source_ids)


def _sanitize_unverified_order_uncertainty(value: str | None) -> str | None:
    if not value:
        return None
    clauses = [clause.strip() for clause in re.split(r"[，,；;。]+", value) if clause.strip()]
    retained = [clause for clause in clauses if not ORDER_CERTAINTY_CLAUSE.search(clause)]
    return "；".join(retained) or None


def _is_grounded_visual_sequence_edge(edge: EventSequenceEdge) -> bool:
    if edge.basis != "visual_state_transition":
        return False
    evidence = edge.evidence
    return all(
        pattern.search(evidence)
        for pattern in (
            VISUAL_EDGE_PRIOR_STATE,
            VISUAL_EDGE_LATER_STATE,
            VISUAL_EDGE_SAME_OBJECT,
            VISUAL_EDGE_STATE_CHANGE,
        )
    )


def _normalize_uncertain_claim(value: str) -> str:
    if value.startswith("用户正在"):
        return "无法确认用户是否" + value.removeprefix("用户正在")
    if value.startswith("正在进行"):
        return "无法确认是否正在进行" + value.removeprefix("正在进行")
    return value


def _strip_unobservable_viewing_claim(value: str) -> str:
    return re.sub(
        r"((?:观众|顾客)[^。；]{0,20}?)(?:观看|欣赏)(?:[^。；]{0,8})表演",
        r"\1",
        value,
    )


class OpenAICompatibleClient:
    provider_name = "openai_compatible"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model_id: str,
        timeout_seconds: float,
        max_output_tokens: int,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_id = model_id
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens

    @staticmethod
    def _data_url(path: Path) -> str:
        media_type = mimetypes.guess_type(path.name)[0] or "image/jpeg"
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"data:{media_type};base64,{encoded}"

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions", headers=self._headers(), json=payload
            )
        if response.is_error:
            logger.warning(
                "provider_http_error status_code=%s content_type=%s error_kind=%s",
                response.status_code,
                response.headers.get("content-type", "missing").split(";", 1)[0],
                self._safe_provider_error_kind(response),
            )
        response.raise_for_status()
        try:
            body = response.json()
        except ValueError as exc:
            raise InvalidModelResponseError("provider returned a non-JSON response") from exc
        if not isinstance(body, dict):
            raise InvalidModelResponseError("provider returned a non-object response")
        return body

    @staticmethod
    def _safe_provider_error_kind(response: httpx.Response) -> str:
        """Extract an error category without logging provider prose or request content."""
        try:
            body = response.json()
        except ValueError:
            return "non_json"
        error = body.get("error") if isinstance(body, dict) else None
        if not isinstance(error, dict):
            return "json_without_error_object"
        for key in ("code", "type"):
            value = error.get(key)
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", value):
                return value
        return "error_object_without_safe_kind"

    @staticmethod
    def _decode_json_object(
        raw: Any, required_keys: frozenset[str] = frozenset()
    ) -> dict[str, Any]:
        if isinstance(raw, dict):
            return raw
        if not isinstance(raw, str):
            raise InvalidModelResponseError("provider content is not text or an object")

        text = raw.strip()
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

        decoder = json.JSONDecoder()
        for index, character in enumerate(text):
            if character != "{":
                continue
            try:
                candidate, _ = decoder.raw_decode(text[index:])
            except json.JSONDecodeError:
                continue
            if isinstance(candidate, dict) and required_keys.issubset(candidate):
                return candidate
        raise InvalidModelResponseError("provider content does not contain a valid answer object")

    @classmethod
    def _parse_answer_schema(cls, body: dict[str, Any], *, attempt: str) -> VisualAnswer:
        try:
            raw = body["choices"][0]["message"]["content"]
            parsed = cls._decode_json_object(raw, frozenset({"answer", "confidence", "citations"}))
        except (KeyError, IndexError, TypeError, InvalidModelResponseError) as exc:
            cls._log_answer_parse_failure(
                body=body,
                attempt=attempt,
                failure="json_object_not_found",
            )
            raise InvalidModelResponseError("provider returned invalid structured output") from exc

        try:
            return VisualAnswer.model_validate(
                cls._normalize_answer_payload(parsed, attempt=attempt)
            )
        except ValidationError as exc:
            validation_errors = cls._validation_error_summary(exc)
            cls._log_answer_parse_failure(
                body=body,
                attempt=attempt,
                failure="schema_validation",
                validation_errors=validation_errors,
            )
            raise InvalidModelResponseError(
                "provider returned invalid structured output",
                validation_errors=validation_errors,
            ) from exc

    @staticmethod
    def _normalize_answer_payload(parsed: dict[str, Any], *, attempt: str) -> dict[str, Any]:
        """Use a conservative confidence default without inventing visual evidence."""
        if "confidence" in parsed:
            return parsed
        normalized = dict(parsed)
        normalized["confidence"] = MISSING_ANSWER_CONFIDENCE
        logger.warning(
            "visual_answer_normalized attempt=%s applied=missing_confidence default=%s",
            attempt,
            MISSING_ANSWER_CONFIDENCE,
        )
        return normalized

    @classmethod
    def _parse_answer(
        cls,
        body: dict[str, Any],
        valid_ids: list[str],
        *,
        question: str,
        attempt: str,
    ) -> VisualAnswer:
        answer = cls._parse_answer_schema(body, attempt=attempt)
        answer = cls._normalize_answer_citations(answer, valid_ids, attempt=attempt)
        if any(citation.asset_id not in set(valid_ids) for citation in answer.citations):
            cls._log_answer_parse_failure(
                body=body,
                attempt=attempt,
                failure="unknown_citation",
            )
            raise InvalidModelCitationError("provider returned a citation for an unknown asset")
        cls._reject_repair_instruction_leak(answer, body=body, attempt=attempt)
        cls._validate_visual_answer_semantics(
            question,
            answer,
            body=body,
            attempt=attempt,
        )
        return answer

    @classmethod
    def _validate_visual_answer_semantics(
        cls,
        question: str,
        answer: VisualAnswer,
        *,
        body: dict[str, Any],
        attempt: str,
    ) -> None:
        if not OCCURRENCE_STATUS_QUESTION.search(question):
            return
        combined = " ".join(value for value in (answer.answer, answer.uncertainty) if value)
        if any(marker in combined for marker in OCCURRENCE_UNCERTAINTY_MARKERS):
            return
        validation_errors = [{"location": "answer", "type": "occurrence_status_not_acknowledged"}]
        cls._log_answer_parse_failure(
            body=body,
            attempt=attempt,
            failure="occurrence_status_not_acknowledged",
            validation_errors=validation_errors,
        )
        raise InvalidModelResponseError(
            "provider did not distinguish a recorded plan from an occurred event",
            validation_errors=validation_errors,
        )

    @classmethod
    def _reject_repair_instruction_leak(
        cls,
        answer: VisualAnswer,
        *,
        body: dict[str, Any],
        attempt: str,
    ) -> None:
        """Reject internal repair prose even when the JSON schema is otherwise valid."""
        normalized_answer = " ".join(answer.answer.split()).lower()
        if not any(pattern.lower() in normalized_answer for pattern in QA_REPAIR_LEAK_PATTERNS):
            return
        cls._log_answer_parse_failure(
            body=body,
            attempt=attempt,
            failure="repair_instruction_leak",
        )
        raise InvalidModelResponseError(
            "provider echoed an internal repair instruction instead of answering"
        )

    @classmethod
    def _normalize_answer_citations(
        cls, answer: VisualAnswer, valid_ids: list[str], *, attempt: str
    ) -> VisualAnswer:
        """Map only deterministic position aliases; evidence text remains model-provided."""
        valid_id_set = set(valid_ids)
        aliases_mapped = 0
        citations = []
        for citation in answer.citations:
            if citation.asset_id in valid_id_set:
                citations.append(citation)
                continue
            alias_index = cls._source_alias_index(citation.asset_id, len(valid_ids))
            if alias_index is None:
                citations.append(citation)
                continue
            citations.append(citation.model_copy(update={"asset_id": valid_ids[alias_index]}))
            aliases_mapped += 1

        if aliases_mapped:
            logger.warning(
                "visual_answer_normalized attempt=%s applied=source_alias_mapping "
                "aliases_mapped=%s",
                attempt,
                aliases_mapped,
            )
        return answer.model_copy(update={"citations": citations})

    @staticmethod
    def _raw_content(body: dict[str, Any]) -> str:
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            return "<无法读取上一次输出>"
        return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)

    @staticmethod
    def _usage(body: dict[str, Any]) -> tuple[int, int]:
        usage = body.get("usage") or {}
        return int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)

    @classmethod
    def _event_response_diagnostics(cls, body: dict[str, Any]) -> dict[str, Any]:
        """Return non-sensitive response metadata for structured-output debugging."""
        finish_reason = None
        raw: Any = None
        try:
            choice = body["choices"][0]
            finish_reason = choice.get("finish_reason")
            raw = choice["message"]["content"]
        except (KeyError, IndexError, TypeError):
            pass

        if isinstance(raw, str):
            content_chars = len(raw)
            content_type = "text"
        elif raw is None:
            content_chars = 0
            content_type = "missing"
        else:
            content_chars = len(json.dumps(raw, ensure_ascii=False))
            content_type = type(raw).__name__

        _, completion_tokens = cls._usage(body)
        return {
            "finish_reason": finish_reason,
            "completion_tokens": completion_tokens,
            "content_chars": content_chars,
            "content_type": content_type,
        }

    @staticmethod
    def _validation_error_summary(exc: ValidationError) -> list[dict[str, str]]:
        return [
            {
                "location": ".".join(str(part) for part in error["loc"]),
                "type": error["type"],
            }
            for error in exc.errors(include_url=False, include_context=False, include_input=False)
        ]

    @staticmethod
    def _normalize_event_payload(parsed: dict[str, Any], *, attempt: str) -> dict[str, Any]:
        """Apply narrow, explicit compatibility defaults before strict validation."""
        events = parsed.get("events")
        if not isinstance(events, list):
            return parsed

        missing_confidence_count = 0
        string_to_list_count = 0
        normalized_events: list[Any] = []
        for event in events:
            if not isinstance(event, dict):
                normalized_events.append(event)
                continue
            normalized_event = dict(event)
            for field_name in EVENT_STRING_LIST_FIELDS:
                value = normalized_event.get(field_name)
                if isinstance(value, str) and value.strip():
                    normalized_event[field_name] = [value]
                    string_to_list_count += 1
            if "confidence" not in normalized_event:
                normalized_event["confidence"] = MISSING_MODEL_CONFIDENCE
                missing_confidence_count += 1
            normalized_events.append(normalized_event)

        normalized = dict(parsed)
        normalized["events"] = normalized_events
        if missing_confidence_count:
            logger.warning(
                "event_extraction_normalized attempt=%s applied=missing_confidence "
                "count=%s default=%s",
                attempt,
                missing_confidence_count,
                MISSING_MODEL_CONFIDENCE,
            )
        if string_to_list_count:
            logger.warning(
                "event_extraction_normalized attempt=%s applied=string_to_list count=%s",
                attempt,
                string_to_list_count,
            )

        valid_events: list[dict[str, Any]] = []
        invalid_event_count = 0
        for event in normalized_events:
            try:
                validated = EventCreate.model_validate(event)
            except (TypeError, ValidationError):
                invalid_event_count += 1
            else:
                valid_events.append(validated.model_dump(mode="json"))

        if valid_events and invalid_event_count:
            normalized["events"] = valid_events
            logger.warning(
                "event_extraction_normalized attempt=%s "
                "applied=drop_invalid_event_candidates dropped=%s kept=%s",
                attempt,
                invalid_event_count,
                len(valid_events),
            )
        return normalized

    @classmethod
    def _log_event_parse_failure(
        cls,
        *,
        body: dict[str, Any],
        attempt: str,
        failure: str,
        validation_errors: list[dict[str, str]] | None = None,
    ) -> None:
        diagnostics = cls._event_response_diagnostics(body)
        logger.warning(
            "event_extraction_parse_failed attempt=%s failure=%s "
            "finish_reason=%s completion_tokens=%s content_chars=%s content_type=%s "
            "validation_errors=%s",
            attempt,
            failure,
            diagnostics["finish_reason"],
            diagnostics["completion_tokens"],
            diagnostics["content_chars"],
            diagnostics["content_type"],
            validation_errors or [],
        )

    @classmethod
    def _log_answer_parse_failure(
        cls,
        *,
        body: dict[str, Any],
        attempt: str,
        failure: str,
        validation_errors: list[dict[str, str]] | None = None,
    ) -> None:
        """Log only response shape metadata; never log model content or images."""
        diagnostics = cls._event_response_diagnostics(body)
        logger.warning(
            "visual_answer_parse_failed attempt=%s failure=%s "
            "finish_reason=%s completion_tokens=%s content_chars=%s content_type=%s "
            "validation_errors=%s",
            attempt,
            failure,
            diagnostics["finish_reason"],
            diagnostics["completion_tokens"],
            diagnostics["content_chars"],
            diagnostics["content_type"],
            validation_errors or [],
        )

    @staticmethod
    def _source_alias_index(source_id: str, asset_count: int) -> int | None:
        normalized = source_id.strip().lower()
        one_based = re.fullmatch(r"(?:src|source|asset|image|img)[ _-]?(\d+)", normalized)
        if one_based:
            ordinal = int(one_based.group(1))
            index = 0 if ordinal == 0 else ordinal - 1
            return index if 0 <= index < asset_count else None

        zero_based = re.fullmatch(r"position[_-]?(\d+)", normalized)
        if zero_based:
            index = int(zero_based.group(1))
            return index if 0 <= index < asset_count else None
        return None

    @classmethod
    def _normalize_event_citations(
        cls,
        output: EventExtractionOutput,
        valid_ids: list[str],
        *,
        attempt: str,
    ) -> EventExtractionOutput:
        valid_id_set = set(valid_ids)
        input_positions = {asset_id: index for index, asset_id in enumerate(valid_ids)}
        normalized_events: list[EventCreate] = []
        events_without_valid_sources: list[EventCreate] = []
        aliases_mapped = 0
        unknown_sources_dropped = 0

        for event in output.events:
            mapped_sources: list[str] = []
            source_mapping: dict[str, str] = {}
            unresolved_sources = 0
            for source_id in event.source_ids:
                if source_id in valid_id_set:
                    mapped_sources.append(source_id)
                    source_mapping[source_id] = source_id
                    continue
                alias_index = cls._source_alias_index(source_id, len(valid_ids))
                if alias_index is None:
                    unresolved_sources += 1
                    continue
                mapped_sources.append(valid_ids[alias_index])
                source_mapping[source_id] = valid_ids[alias_index]
                aliases_mapped += 1

            mapped_sources = sorted(
                set(mapped_sources),
                key=input_positions.__getitem__,
            )
            if not mapped_sources:
                events_without_valid_sources.append(event)
                continue
            mapped_edges = []
            seen_pairs: set[tuple[str, str]] = set()
            for edge in event.sequence_edges:
                before = source_mapping.get(edge.before_source_id)
                after = source_mapping.get(edge.after_source_id)
                pair = (before, after)
                if before is None or after is None or before == after or pair in seen_pairs:
                    continue
                seen_pairs.add(pair)
                mapped_edges.append(
                    edge.model_copy(update={"before_source_id": before, "after_source_id": after})
                )
            unknown_sources_dropped += unresolved_sources
            normalized_events.append(
                EventCreate.model_validate(
                    event.model_dump()
                    | {"source_ids": mapped_sources, "sequence_edges": mapped_edges}
                )
            )

        if not normalized_events:
            return output

        if aliases_mapped or unknown_sources_dropped or events_without_valid_sources:
            logger.warning(
                "event_extraction_normalized attempt=%s applied=source_alias_mapping "
                "aliases_mapped=%s unknown_sources_dropped=%s events_dropped=%s",
                attempt,
                aliases_mapped,
                unknown_sources_dropped,
                len(events_without_valid_sources),
            )
        return output.model_copy(update={"events": normalized_events})

    @classmethod
    def _normalize_event_semantics(
        cls,
        output: EventExtractionOutput,
        *,
        attempt: str,
    ) -> EventExtractionOutput:
        normalized_events: list[EventCreate] = []
        split_count = 0
        downgraded_count = 0
        sequence_edges_dropped = 0
        for event in output.events:
            grounded_edges = [
                edge for edge in event.sequence_edges if _is_grounded_visual_sequence_edge(edge)
            ]
            sequence_edges_dropped += len(event.sequence_edges) - len(grounded_edges)
            normalized_facts = [
                _strip_unobservable_viewing_claim(fact) for fact in event.visible_facts
            ]
            normalized_uncertainty = list(
                dict.fromkeys(_normalize_uncertain_claim(claim) for claim in event.uncertain_claims)
            )
            event = event.model_copy(
                update={
                    "visible_facts": normalized_facts,
                    "uncertain_claims": normalized_uncertainty,
                    "sequence_edges": grounded_edges,
                }
            )
            if not event.sequence_edges:
                sanitized_claims = [
                    sanitized
                    for claim in event.uncertain_claims
                    if (sanitized := _sanitize_unverified_order_uncertainty(claim))
                ]
                if sanitized_claims != event.uncertain_claims:
                    event = event.model_copy(update={"uncertain_claims": sanitized_claims})
            is_topic_aggregation = (
                len(event.source_ids) > 1
                and len(event.visible_facts) == len(event.source_ids)
                and event.start_time is None
                and event.end_time is None
                and event.place_text is None
                and not event.people
                and any(term in event.activity for term in TOPIC_AGGREGATION_TERMS)
            )
            if is_topic_aggregation:
                for source_id, fact in zip(event.source_ids, event.visible_facts, strict=True):
                    normalized_events.append(
                        event.model_copy(
                            update={
                                "source_ids": [source_id],
                                "activity": fact,
                                "visible_facts": [fact],
                                "uncertain_claims": [],
                                "sequence_edges": [],
                                "confidence": min(event.confidence, 0.6),
                            }
                        )
                    )
                split_count += 1
                continue

            visible_text = " ".join(event.visible_facts)
            safe_tags = [
                tag
                for tag in event.tags
                if not any(
                    term in tag and term not in visible_text for term in UNSUPPORTED_ACTIVITY_TERMS
                )
            ]
            if safe_tags != event.tags:
                event = event.model_copy(update={"tags": safe_tags})
            unsupported_terms = {
                term
                for term in UNSUPPORTED_ACTIVITY_TERMS
                if term in event.activity and term not in visible_text
            }
            if unsupported_terms:
                grounded_activity = "；".join(event.visible_facts[:3])[:500]
                event = event.model_copy(
                    update={
                        "activity": grounded_activity,
                        "tags": safe_tags,
                        "confidence": min(event.confidence, 0.6),
                    }
                )
                downgraded_count += 1
            if (
                len(event.source_ids) > 1
                and len(event.visible_facts) > 1
                and event.start_time is None
                and event.end_time is None
                and not _has_unique_total_sequence(event)
            ):
                event = event.model_copy(
                    update={
                        "uncertain_claims": list(
                            dict.fromkeys([*event.uncertain_claims, ORDERING_UNCERTAINTY])
                        )
                    }
                )
            normalized_events.append(event)

        if split_count or downgraded_count or sequence_edges_dropped:
            logger.warning(
                "event_extraction_normalized attempt=%s applied=semantic_grounding "
                "topic_aggregations_split=%s unsupported_activities_downgraded=%s "
                "sequence_edges_dropped=%s",
                attempt,
                split_count,
                downgraded_count,
                sequence_edges_dropped,
            )
        return output.model_copy(update={"events": normalized_events})

    @classmethod
    def _grounded_answer_to_event(
        cls,
        answer: VisualAnswer,
        valid_ids: list[str],
        *,
        conservative_multi_image_order: bool = False,
    ) -> EventExtractionOutput:
        valid_id_set = set(valid_ids)
        mapped_evidence: list[tuple[int, str]] = []
        unknown_citations = 0
        for citation in answer.citations:
            if citation.asset_id in valid_id_set:
                asset_index = valid_ids.index(citation.asset_id)
            else:
                alias_index = cls._source_alias_index(citation.asset_id, len(valid_ids))
                if alias_index is None:
                    unknown_citations += 1
                    continue
                asset_index = alias_index
            mapped_evidence.append((asset_index, citation.evidence.strip()))

        if not mapped_evidence:
            raise InvalidModelCitationError(
                "grounded fallback did not return a citation for an input asset"
            )

        mapped_evidence.sort(key=lambda item: item[0])
        source_ids = list(dict.fromkeys(valid_ids[index] for index, _ in mapped_evidence))
        visible_facts = list(dict.fromkeys(evidence for _, evidence in mapped_evidence if evidence))
        if not visible_facts:
            raise InvalidModelResponseError("grounded fallback did not return visible evidence")

        uncertainty = _sanitize_unverified_order_uncertainty(answer.uncertainty)
        uncertain_claims = [uncertainty] if uncertainty else []
        activity = answer.answer
        if conservative_multi_image_order and set(source_ids) != set(valid_ids):
            raise InvalidModelCitationError("grounded fallback omitted one or more input assets")
        if conservative_multi_image_order and len(source_ids) > 1:
            ordering_uncertainty = "多图内容的发生顺序无法仅凭素材输入顺序确认"
            uncertain_claims.append(ordering_uncertainty)
            uncertainty = "；".join(uncertain_claims)
            activity = ("多张图片分别记录了以下可见内容：" + "；".join(visible_facts))[:500]
        if unknown_citations:
            logger.warning(
                "event_extraction_grounded_fallback unknown_citations_dropped=%s",
                unknown_citations,
            )
        event = EventCreate(
            source_ids=source_ids,
            activity=activity,
            visible_facts=visible_facts,
            uncertain_claims=list(dict.fromkeys(uncertain_claims)),
            confidence=ANSWER_CONFIDENCE_TO_EVENT[answer.confidence],
        )
        return EventExtractionOutput(
            events=[event],
            insufficient_evidence=False,
            uncertainty=uncertainty,
        )

    async def _extract_events_with_grounded_fallback(
        self,
        *,
        content: list[dict[str, Any]],
        valid_ids: list[str],
        fallback_prompt: str,
        input_tokens: int,
        output_tokens: int,
        reason: str,
        conservative_multi_image_order: bool = False,
    ) -> EventExtractionResult:
        logger.warning(
            "event_extraction_strategy selected=grounded_fallback reason=%s",
            reason,
        )
        fallback_payload = {
            "model": self.model_id,
            "messages": [
                {"role": "system", "content": fallback_prompt},
                {"role": "user", "content": content},
            ],
            "temperature": 0.1,
            "max_tokens": self.max_output_tokens,
            "response_format": {"type": "json_object"},
        }
        fallback_body = await self._post(fallback_payload)
        fallback_input_tokens, fallback_output_tokens = self._usage(fallback_body)
        answer = self._parse_answer_schema(fallback_body, attempt="grounded_fallback")
        output = self._grounded_answer_to_event(
            answer,
            valid_ids,
            conservative_multi_image_order=conservative_multi_image_order,
        )
        return EventExtractionResult(
            output=output,
            extraction_strategy="grounded_fallback",
            input_tokens=input_tokens + fallback_input_tokens,
            output_tokens=output_tokens + fallback_output_tokens,
        )

    async def answer(self, question: str, assets: list[tuple[str, Path]]) -> GenerationResult:
        content: list[dict[str, Any]] = [{"type": "text", "text": question}]
        for position, (asset_id, path) in enumerate(assets, start=1):
            content.extend(
                [
                    {
                        "type": "text",
                        "text": (f"citation_ref: src_{position}; asset_id: {asset_id}"),
                    },
                    {"type": "image_url", "image_url": {"url": self._data_url(path)}},
                ]
            )
        payload = {
            "model": self.model_id,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
            "temperature": 0.1,
            "max_tokens": self.max_output_tokens,
            "response_format": {"type": "json_object"},
        }
        body = await self._post(payload)
        input_tokens, output_tokens = self._usage(body)
        valid_ids = [asset_id for asset_id, _ in assets]
        try:
            answer = self._parse_answer(body, valid_ids, question=question, attempt="initial")
        except ProviderResponseError as exc:
            repair_instruction = (
                "上一次输出未通过 schema 或引用校验。请完整重写。"
                "必须完整提供 answer、confidence、citations、uncertainty 四个顶层字段；"
                "confidence 必须是 high、medium、low 之一。"
                "特别注意 citations 必须是对象数组，每项必须严格包含字符串字段 "
                'asset_id 和 evidence，例如：[{"asset_id":"src_1",'
                '"evidence":"画面中可见的证据"}]。'
                "asset_id 必须填写输入中给出的 citation_ref（src_数字），"
                "不能填写长 UUID 或其他名称。"
                "answer 必须直接回答最初的图片问题；严禁复述本条修复指令、"
                "schema 说明或任何内部提示。只输出 JSON。"
            )
            if isinstance(exc, InvalidModelResponseError) and exc.validation_errors:
                repair_instruction += (
                    "上一次输出的具体校验错误（仅字段路径和错误类型）："
                    + json.dumps(exc.validation_errors, ensure_ascii=False)
                )
            if OCCURRENCE_STATUS_QUESTION.search(question):
                repair_instruction += (
                    "原问题询问计划或沟通内容是否已经发生。必须明确说明仅凭截图"
                    "无法确认发生状态；禁止写成已经发生或尚未发生。"
                )
            payload["messages"].extend(
                [
                    {"role": "assistant", "content": self._raw_content(body)},
                    {
                        "role": "user",
                        "content": repair_instruction,
                    },
                ]
            )
            body = await self._post(payload)
            retry_input_tokens, retry_output_tokens = self._usage(body)
            input_tokens += retry_input_tokens
            output_tokens += retry_output_tokens
            answer = self._parse_answer(body, valid_ids, question=question, attempt="repair")
        return GenerationResult(
            answer=answer,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    @classmethod
    def _parse_events(
        cls,
        body: dict[str, Any],
        valid_ids: list[str],
        *,
        attempt: str,
        semantic_grounding: bool = False,
    ) -> EventExtractionOutput:
        try:
            raw = body["choices"][0]["message"]["content"]
            parsed = cls._decode_json_object(raw, frozenset({"events"}))
        except (KeyError, IndexError, TypeError, InvalidModelResponseError) as exc:
            cls._log_event_parse_failure(
                body=body,
                attempt=attempt,
                failure="json_object_not_found",
            )
            raise InvalidModelResponseError(
                "provider returned invalid event extraction output"
            ) from exc

        try:
            parsed = cls._normalize_event_payload(parsed, attempt=attempt)
            output = EventExtractionOutput.model_validate(parsed)
        except ValidationError as exc:
            validation_errors = cls._validation_error_summary(exc)
            cls._log_event_parse_failure(
                body=body,
                attempt=attempt,
                failure="schema_validation",
                validation_errors=validation_errors,
            )
            raise InvalidModelResponseError(
                "provider returned invalid event extraction output",
                validation_errors=validation_errors,
            ) from exc

        output = cls._normalize_event_citations(output, valid_ids, attempt=attempt)
        if semantic_grounding:
            output = cls._normalize_event_semantics(output, attempt=attempt)
        referenced_ids = {asset_id for event in output.events for asset_id in event.source_ids}
        if not referenced_ids.issubset(set(valid_ids)):
            cls._log_event_parse_failure(
                body=body,
                attempt=attempt,
                failure="unknown_citation",
            )
            raise InvalidModelCitationError(
                "provider returned an event reference for an unknown asset"
            )
        if semantic_grounding and referenced_ids != set(valid_ids):
            cls._log_event_parse_failure(
                body=body,
                attempt=attempt,
                failure="incomplete_source_coverage",
            )
            raise InvalidModelCitationError(
                "provider omitted one or more input assets from event evidence"
            )
        return output

    async def extract_events(
        self, assets: list[EventAssetInput], prompt: EventExtractionPrompt
    ) -> EventExtractionResult:
        content: list[dict[str, Any]] = [
            {
                "type": "text",
                "text": (
                    "请按下面的输入顺序分析素材并抽取 Event。"
                    "每张素材提供短 source_ref；source_ids 必须使用 source_ref。"
                ),
            }
        ]
        for asset in assets:
            captured_at = asset.captured_at.isoformat() if asset.captured_at else "unknown"
            content.extend(
                [
                    {
                        "type": "text",
                        "text": (
                            f"position: {asset.position}; source_ref: src_{asset.position + 1}; "
                            f"asset_id: {asset.asset_id}; "
                            f"captured_at: {captured_at}"
                        ),
                    },
                    {"type": "image_url", "image_url": {"url": self._data_url(asset.path)}},
                ]
            )
        payload = {
            "model": self.model_id,
            "messages": [
                {"role": "system", "content": prompt.system},
                {"role": "user", "content": content},
            ],
            "temperature": 0.1,
            "max_tokens": self.max_output_tokens,
            "response_format": {"type": "json_object"},
        }
        body = await self._post(payload)
        input_tokens, output_tokens = self._usage(body)
        valid_ids = [asset.asset_id for asset in assets]
        semantic_grounding = prompt.version in {"event_extraction_v6", "event_extraction_v7"}
        if prompt.grounded_fallback is not None:
            try:
                output = self._parse_events(
                    body,
                    valid_ids,
                    attempt="initial",
                    semantic_grounding=semantic_grounding,
                )
            except ProviderResponseError as exc:
                fallback_reason = type(exc).__name__
            else:
                if not output.insufficient_evidence:
                    if prompt.version == "event_extraction_v7":
                        output = add_captured_at_sequence_edges(output, assets)
                    return EventExtractionResult(
                        output=output,
                        extraction_strategy="direct_event",
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                    )
                fallback_reason = "insufficient_evidence"
            fallback_result = await self._extract_events_with_grounded_fallback(
                content=content,
                valid_ids=valid_ids,
                fallback_prompt=prompt.grounded_fallback,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                reason=fallback_reason,
                conservative_multi_image_order=semantic_grounding,
            )
            if prompt.version == "event_extraction_v7":
                fallback_result.output = add_captured_at_sequence_edges(
                    fallback_result.output, assets
                )
            return fallback_result

        followup_used = False
        try:
            output = self._parse_events(
                body,
                valid_ids,
                attempt="initial",
                semantic_grounding=semantic_grounding,
            )
        except ProviderResponseError as exc:
            followup_used = True
            repair_instruction = prompt.repair
            if isinstance(exc, InvalidModelResponseError) and exc.validation_errors:
                repair_instruction += (
                    "\n上一次输出的具体校验错误（仅字段路径和错误类型）："
                    + json.dumps(exc.validation_errors, ensure_ascii=False)
                )
            payload["messages"].extend(
                [
                    {"role": "assistant", "content": self._raw_content(body)},
                    {"role": "user", "content": repair_instruction},
                ]
            )
            body = await self._post(payload)
            retry_input_tokens, retry_output_tokens = self._usage(body)
            input_tokens += retry_input_tokens
            output_tokens += retry_output_tokens
            output = self._parse_events(
                body,
                valid_ids,
                attempt="repair",
                semantic_grounding=semantic_grounding,
            )

        if (
            output.insufficient_evidence
            and prompt.evidence_recheck is not None
            and not followup_used
        ):
            original_output = output
            payload["messages"].extend(
                [
                    {"role": "assistant", "content": self._raw_content(body)},
                    {"role": "user", "content": prompt.evidence_recheck},
                ]
            )
            recheck_body = await self._post(payload)
            recheck_input_tokens, recheck_output_tokens = self._usage(recheck_body)
            input_tokens += recheck_input_tokens
            output_tokens += recheck_output_tokens
            try:
                output = self._parse_events(
                    recheck_body,
                    valid_ids,
                    attempt="evidence_recheck",
                    semantic_grounding=semantic_grounding,
                )
            except ProviderResponseError as exc:
                logger.warning(
                    "event_extraction_evidence_recheck outcome=invalid_fallback error_type=%s",
                    type(exc).__name__,
                )
                output = original_output
            else:
                outcome = (
                    "still_insufficient" if output.insufficient_evidence else "events_recovered"
                )
                logger.warning(
                    "event_extraction_evidence_recheck outcome=%s event_count=%s",
                    outcome,
                    len(output.events),
                )
        if prompt.version == "event_extraction_v7":
            output = add_captured_at_sequence_edges(output, assets)
        return EventExtractionResult(
            output=output,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    @classmethod
    def _parse_diary(
        cls, body: dict[str, Any], event_count: int, *, attempt: str
    ) -> DiaryDraftOutput:
        try:
            payload = cls._decode_json_object(
                cls._raw_content(body), required_keys=frozenset({"paragraphs"})
            )
        except ProviderResponseError:
            cls._log_diary_parse_failure(body=body, attempt=attempt, failure="json_decode")
            raise
        payload = cls._normalize_diary_payload(payload, attempt=attempt)
        try:
            output = DiaryDraftOutput.model_validate(payload)
        except ValidationError as exc:
            validation_errors = cls._validation_error_summary(exc)
            cls._log_diary_parse_failure(
                body=body,
                attempt=attempt,
                failure="schema_validation",
                validation_errors=validation_errors,
            )
            raise InvalidModelResponseError(
                "provider returned invalid diary output", validation_errors=validation_errors
            ) from exc
        output = cls._normalize_zero_based_diary_refs(output, event_count, attempt=attempt)
        output = cls._normalize_single_event_diary_refs(output, event_count, attempt=attempt)

        valid_refs = set(range(1, event_count + 1))
        paragraph_refs = {
            event_ref for paragraph in output.paragraphs for event_ref in paragraph.event_refs
        }
        conflict_refs = {
            event_ref for conflict in output.conflicts for event_ref in conflict.event_refs
        }
        if not paragraph_refs.issubset(valid_refs) or not conflict_refs.issubset(valid_refs):
            validation_errors = [{"location": "event_refs", "type": "unknown_event_ref"}]
            cls._log_diary_parse_failure(body=body, attempt=attempt, failure="unknown_event_ref")
            raise InvalidModelCitationError(
                "provider returned an unknown diary event reference",
                validation_errors=validation_errors,
            )
        if paragraph_refs != valid_refs:
            validation_errors = [{"location": "event_refs", "type": "missing_event_ref"}]
            cls._log_diary_parse_failure(body=body, attempt=attempt, failure="missing_event_ref")
            raise InvalidModelCitationError(
                "provider omitted an input event from the diary",
                validation_errors=validation_errors,
            )
        return output

    @staticmethod
    def _normalize_zero_based_diary_refs(
        output: DiaryDraftOutput, event_count: int, *, attempt: str
    ) -> DiaryDraftOutput:
        """Map an explicit 0-based ordinal convention without inventing evidence links."""
        references = [
            event_ref for paragraph in output.paragraphs for event_ref in paragraph.event_refs
        ] + [event_ref for conflict in output.conflicts for event_ref in conflict.event_refs]
        if (
            not references
            or 0 not in references
            or not all(0 <= event_ref < event_count for event_ref in references)
        ):
            return output

        paragraphs = [
            paragraph.model_copy(
                update={"event_refs": [event_ref + 1 for event_ref in paragraph.event_refs]}
            )
            for paragraph in output.paragraphs
        ]
        conflicts = [
            conflict.model_copy(
                update={"event_refs": [event_ref + 1 for event_ref in conflict.event_refs]}
            )
            for conflict in output.conflicts
        ]
        logger.warning(
            "diary_normalized attempt=%s applied=zero_based_event_refs reference_count=%s",
            attempt,
            len(references),
        )
        return output.model_copy(update={"paragraphs": paragraphs, "conflicts": conflicts})

    @staticmethod
    def _normalize_single_event_diary_refs(
        output: DiaryDraftOutput, event_count: int, *, attempt: str
    ) -> DiaryDraftOutput:
        """Collapse references only when one input Event makes the target unambiguous."""
        if event_count != 1:
            return output
        references = [
            event_ref for paragraph in output.paragraphs for event_ref in paragraph.event_refs
        ] + [event_ref for conflict in output.conflicts for event_ref in conflict.event_refs]
        if all(event_ref == 1 for event_ref in references):
            return output

        paragraphs = [
            paragraph.model_copy(update={"event_refs": [1]}) for paragraph in output.paragraphs
        ]
        conflicts = [
            conflict.model_copy(update={"event_refs": [1]}) for conflict in output.conflicts
        ]
        logger.warning(
            "diary_normalized attempt=%s applied=single_event_reference_collapse "
            "reference_count=%s",
            attempt,
            len(references),
        )
        return output.model_copy(update={"paragraphs": paragraphs, "conflicts": conflicts})

    @staticmethod
    def _normalize_diary_payload(parsed: dict[str, Any], *, attempt: str) -> dict[str, Any]:
        """Default only optional Diary fields; never construct text or evidence references."""
        normalized = dict(parsed)
        missing_fields: list[str] = []
        for field_name, default in (("title", None), ("conflicts", [])):
            if field_name not in normalized:
                normalized[field_name] = default
                missing_fields.append(field_name)
        if missing_fields:
            logger.warning(
                "diary_normalized attempt=%s applied=missing_optional_fields fields=%s",
                attempt,
                missing_fields,
            )
        return normalized

    @staticmethod
    def _validate_diary_style(output: DiaryDraftOutput, style: str) -> None:
        paragraph_text = "\n".join(paragraph.text for paragraph in output.paragraphs)
        contains_chinese = bool(re.search(r"[\u4e00-\u9fff]", paragraph_text))
        contains_latin = bool(re.search(r"[A-Za-z]", paragraph_text))
        if style in {"natural", "detailed", "minimal"} and not contains_chinese:
            raise InvalidModelResponseError("provider returned non-Chinese diary text")
        if style == "english" and (contains_chinese or not contains_latin):
            raise InvalidModelResponseError("provider returned non-English diary text")

    @classmethod
    def _validate_diary_sequence_claim(
        cls,
        output: DiaryDraftOutput,
        events: list[EventRecord],
    ) -> None:
        for index, paragraph in enumerate(output.paragraphs):
            cited_events = [events[event_ref - 1] for event_ref in paragraph.event_refs]
            has_unordered_event = any(
                len(event.source_ids) > 1
                and len(event.visible_facts) > 1
                and not _has_unique_total_sequence(event)
                for event in cited_events
            )
            if not has_unordered_event:
                continue
            failure = None
            if MEMORY_SEQUENCE_MARKERS.search(paragraph.text):
                failure = "unsupported_sequence_claim"
            elif not DIARY_SEQUENCE_UNCERTAINTY.search(paragraph.text):
                failure = "missing_sequence_uncertainty"
            if failure is not None:
                raise InvalidModelResponseError(
                    "provider inferred diary order from unordered event facts",
                    validation_errors=[
                        {
                            "location": f"paragraphs.{index}.text",
                            "type": failure,
                        }
                    ],
                )

    @staticmethod
    def _normalize_unordered_diary(
        output: DiaryDraftOutput,
        events: list[EventRecord],
        style: str,
    ) -> DiaryDraftOutput:
        paragraphs: list[DiaryParagraphDraft] = []
        for event_ref, event in enumerate(events, start=1):
            if style == "english":
                text = (
                    f"The cited event records directly visible content from "
                    f"{len(event.source_ids)} source images. The order of those "
                    "observations cannot be determined from the available evidence."
                )
            else:
                prefix = "记录可确认：" if style == "minimal" else "现有记录可以确认："
                visible_facts = "；".join(fact.rstrip("。；; ") for fact in event.visible_facts)
                text = prefix + visible_facts + "。这些内容的发生顺序无法从现有证据确认。"
            paragraphs.append(DiaryParagraphDraft(text=text, event_refs=[event_ref]))
        logger.warning(
            "diary_normalized applied=unordered_visible_facts style=%s event_count=%s",
            style,
            len(events),
        )
        return DiaryDraftOutput(
            title=output.title,
            paragraphs=paragraphs,
            conflicts=output.conflicts,
        )

    async def write_diary(
        self,
        events: list[EventRecord],
        user_input: str | None,
        prompt: DiaryWritingPrompt,
    ) -> DiaryGenerationResult:
        event_payload = [
            {
                "event_ref": position,
                "event": event.model_dump(
                    mode="json",
                    exclude={"id", "created_at", "updated_at"},
                ),
            }
            for position, event in enumerate(events, start=1)
        ]
        user_payload = json.dumps(
            {"events": event_payload, "user_input": user_input},
            ensure_ascii=False,
        )
        payload = {
            "model": self.model_id,
            "messages": [
                {"role": "system", "content": prompt.system},
                {"role": "user", "content": user_payload},
            ],
            "temperature": 0.3,
            "max_tokens": self.max_output_tokens,
            "response_format": {"type": "json_object"},
        }
        body = await self._post(payload)
        input_tokens, output_tokens = self._usage(body)
        try:
            output = self._parse_diary(body, len(events), attempt="initial")
            self._validate_diary_style(output, prompt.style)
            self._validate_diary_sequence_claim(output, events)
        except ProviderResponseError as exc:
            repair_instruction = prompt.repair
            validation_errors = getattr(exc, "validation_errors", [])
            if validation_errors:
                repair_instruction += (
                    "\n上一次输出的具体校验错误（仅字段路径和错误类型）："
                    + json.dumps(validation_errors, ensure_ascii=False)
                )
            payload["messages"].extend(
                [
                    {"role": "assistant", "content": self._raw_content(body)},
                    {"role": "user", "content": repair_instruction},
                ]
            )
            body = await self._post(payload)
            retry_input_tokens, retry_output_tokens = self._usage(body)
            input_tokens += retry_input_tokens
            output_tokens += retry_output_tokens
            output = self._parse_diary(body, len(events), attempt="repair")
            self._validate_diary_style(output, prompt.style)
            try:
                self._validate_diary_sequence_claim(output, events)
            except InvalidModelResponseError as exc:
                failure_types = {item.get("type") for item in exc.validation_errors}
                if not failure_types.intersection(
                    {"unsupported_sequence_claim", "missing_sequence_uncertainty"}
                ):
                    raise
                output = self._normalize_unordered_diary(output, events, prompt.style)
        return DiaryGenerationResult(
            output=output,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    @classmethod
    def _log_diary_parse_failure(
        cls,
        *,
        body: dict[str, Any],
        attempt: str,
        failure: str,
        validation_errors: list[dict[str, str]] | None = None,
    ) -> None:
        """Log response shape metadata only; never log diary prose or source images."""
        diagnostics = cls._event_response_diagnostics(body)
        logger.warning(
            "diary_parse_failed attempt=%s failure=%s "
            "finish_reason=%s completion_tokens=%s content_chars=%s content_type=%s "
            "validation_errors=%s",
            attempt,
            failure,
            diagnostics["finish_reason"],
            diagnostics["completion_tokens"],
            diagnostics["content_chars"],
            diagnostics["content_type"],
            validation_errors or [],
        )

    @classmethod
    def _parse_memory_answer(
        cls, body: dict[str, Any], context_count: int, *, attempt: str
    ) -> MemoryAnswerDraft:
        try:
            payload = cls._decode_json_object(
                cls._raw_content(body),
                required_keys=frozenset(
                    {
                        "answer",
                        "confidence",
                        "event_refs",
                        "insufficient_evidence",
                        "uncertainty",
                    }
                ),
            )
        except ProviderResponseError:
            cls._log_memory_answer_parse_failure(body=body, attempt=attempt, failure="json_decode")
            raise
        try:
            output = MemoryAnswerDraft.model_validate(payload)
        except ValidationError as exc:
            validation_errors = cls._validation_error_summary(exc)
            cls._log_memory_answer_parse_failure(
                body=body,
                attempt=attempt,
                failure="schema_validation",
                validation_errors=validation_errors,
            )
            raise InvalidModelResponseError(
                "provider returned invalid memory answer output",
                validation_errors=validation_errors,
            ) from exc
        valid_refs = set(range(1, context_count + 1))
        if not set(output.event_refs).issubset(valid_refs):
            cls._log_memory_answer_parse_failure(
                body=body, attempt=attempt, failure="unknown_event_ref"
            )
            raise InvalidModelCitationError("provider returned an unknown memory event reference")
        if not output.insufficient_evidence and cls._is_explicit_memory_refusal(output.answer):
            validation_errors = [
                {
                    "location": "insufficient_evidence",
                    "type": "refusal_state_mismatch",
                },
                {"location": "event_refs", "type": "refusal_must_not_cite"},
            ]
            cls._log_memory_answer_parse_failure(
                body=body,
                attempt=attempt,
                failure="refusal_state_mismatch",
                validation_errors=validation_errors,
            )
            raise InvalidModelResponseError(
                "provider returned refusal prose with a supported-answer state",
                validation_errors=validation_errors,
            )
        return output

    @staticmethod
    def _is_explicit_memory_refusal(answer: str) -> bool:
        normalized = " ".join(answer.strip().split())
        return any(pattern.search(normalized) for pattern in MEMORY_EXPLICIT_REFUSAL_PATTERNS)

    @classmethod
    def _validate_memory_sequence_claim(
        cls,
        output: MemoryAnswerDraft,
        contexts: list[MemoryContextInput],
        *,
        body: dict[str, Any],
        attempt: str,
    ) -> None:
        if output.insufficient_evidence:
            return
        cited_contexts = [contexts[event_ref - 1] for event_ref in output.event_refs]
        has_unordered_multi_fact_context = any(
            len(context.event.source_ids) > 1
            and len(context.event.visible_facts) > 1
            and not _has_unique_total_sequence(context.event)
            for context in cited_contexts
        )
        if not has_unordered_multi_fact_context:
            return
        context_marks_order_unknown = any(
            "顺序" in claim and ("无法" in claim or "未经" in claim)
            for context in cited_contexts
            for claim in context.event.uncertain_claims
        )
        combined = " ".join(value for value in (output.answer, output.uncertainty) if value)
        output_acknowledges_unknown_order = bool(
            re.search(
                r"(?:顺序|先后).{0,8}(?:无法|不能|未知|不确定)|"
                r"(?:无法|不能).{0,8}(?:确认|判断).{0,8}(?:顺序|先后)",
                combined,
            )
        )
        failure = None
        if context_marks_order_unknown and not output_acknowledges_unknown_order:
            failure = "missing_sequence_uncertainty"
        elif (
            MEMORY_SEQUENCE_MARKERS.search(output.answer) and not output_acknowledges_unknown_order
        ):
            failure = "unsupported_sequence_claim"
        if failure is None:
            return
        validation_errors = [{"location": "answer", "type": failure}]
        cls._log_memory_answer_parse_failure(
            body=body,
            attempt=attempt,
            failure=failure,
            validation_errors=validation_errors,
        )
        raise InvalidModelResponseError(
            "provider inferred an ordered sequence from unordered event facts",
            validation_errors=validation_errors,
        )

    @staticmethod
    def _normalize_unordered_memory_answer(
        output: MemoryAnswerDraft,
        contexts: list[MemoryContextInput],
    ) -> MemoryAnswerDraft:
        cited_contexts = [contexts[event_ref - 1] for event_ref in output.event_refs]
        visible_facts = list(
            dict.fromkeys(
                fact for context in cited_contexts for fact in context.event.visible_facts
            )
        )
        if not visible_facts:
            raise InvalidModelResponseError(
                "cannot normalize a memory answer without cited visible facts"
            )
        answer = (
            "现有记录可以确认以下可见内容："
            + "；".join(visible_facts)
            + "。这些内容的发生顺序无法从现有证据确认。"
        )[:10000]
        logger.warning(
            "memory_answer_normalized attempt=repair applied=unordered_visible_facts "
            "event_ref_count=%s fact_count=%s",
            len(output.event_refs),
            len(visible_facts),
        )
        return output.model_copy(
            update={
                "answer": answer,
                "confidence": "low",
                "uncertainty": "多图事实没有可验证的先后顺序",
            }
        )

    @classmethod
    def _log_memory_answer_parse_failure(
        cls,
        *,
        body: dict[str, Any],
        attempt: str,
        failure: str,
        validation_errors: list[dict[str, str]] | None = None,
    ) -> None:
        diagnostics = cls._event_response_diagnostics(body)
        logger.warning(
            "memory_answer_parse_failed attempt=%s failure=%s "
            "finish_reason=%s completion_tokens=%s content_chars=%s content_type=%s "
            "validation_errors=%s",
            attempt,
            failure,
            diagnostics["finish_reason"],
            diagnostics["completion_tokens"],
            diagnostics["content_chars"],
            diagnostics["content_type"],
            validation_errors or [],
        )

    async def answer_memory(
        self,
        question: str,
        contexts: list[MemoryContextInput],
        prompt: MemoryAnswerPrompt,
    ) -> MemoryAnswerResult:
        context_payload = [
            {
                "event_ref": context.event_ref,
                "event": context.event.model_dump(
                    mode="json",
                    exclude={"id", "created_at", "updated_at"},
                ),
                "searchable_text": context.searchable_text,
                "diary_ids": context.diary_ids,
            }
            for context in contexts
        ]
        payload = {
            "model": self.model_id,
            "messages": [
                {"role": "system", "content": prompt.system},
                {
                    "role": "user",
                    "content": json.dumps(
                        {"question": question, "retrieved_memories": context_payload},
                        ensure_ascii=False,
                    ),
                },
            ],
            "temperature": 0.1,
            "max_tokens": self.max_output_tokens,
            "response_format": {"type": "json_object"},
        }
        body = await self._post(payload)
        input_tokens, output_tokens = self._usage(body)
        try:
            output = self._parse_memory_answer(body, len(contexts), attempt="initial")
            self._validate_memory_sequence_claim(
                output,
                contexts,
                body=body,
                attempt="initial",
            )
        except ProviderResponseError as exc:
            repair_instruction = prompt.repair
            if isinstance(exc, InvalidModelResponseError) and exc.validation_errors:
                repair_instruction += (
                    "\n上一次输出的具体校验错误（仅字段路径和错误类型）："
                    + json.dumps(exc.validation_errors, ensure_ascii=False)
                )
            payload["messages"].extend(
                [
                    {"role": "assistant", "content": self._raw_content(body)},
                    {"role": "user", "content": repair_instruction},
                ]
            )
            body = await self._post(payload)
            retry_input_tokens, retry_output_tokens = self._usage(body)
            input_tokens += retry_input_tokens
            output_tokens += retry_output_tokens
            output = self._parse_memory_answer(body, len(contexts), attempt="repair")
            try:
                self._validate_memory_sequence_claim(
                    output,
                    contexts,
                    body=body,
                    attempt="repair",
                )
            except InvalidModelResponseError as sequence_error:
                sequence_failures = {item.get("type") for item in sequence_error.validation_errors}
                if not sequence_failures.intersection(
                    {"unsupported_sequence_claim", "missing_sequence_uncertainty"}
                ):
                    raise
                output = self._normalize_unordered_memory_answer(output, contexts)
        return MemoryAnswerResult(
            output=output,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    async def healthcheck(self) -> None:
        async with httpx.AsyncClient(timeout=min(self.timeout_seconds, 10)) as client:
            response = await client.get(f"{self.base_url}/models", headers=self._headers())
        response.raise_for_status()
        try:
            body = response.json()
            if not isinstance(body, dict) or not isinstance(body.get("data"), list):
                raise TypeError("model catalog data must be a list")
            models = body["data"]
            available_ids = {
                item["id"]
                for item in models
                if isinstance(item, dict) and isinstance(item.get("id"), str)
            }
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidModelResponseError("provider returned an invalid model catalog") from exc
        if self.model_id not in available_ids:
            logger.warning(
                "provider_model_unavailable configured_model_present=false "
                "available_model_count=%s",
                len(available_ids),
            )
            raise ProviderModelUnavailableError(
                "configured model is not present in the provider catalog"
            )
