from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domain import (
    AssetProcessingStatus,
    DiaryRecord,
    DiaryStyle,
    EventRecord,
    EventSequenceEdge,
)


def _normalize_identifiers(values: list[str], field_name: str) -> list[str]:
    normalized = [value.strip() for value in values]
    if any(not value for value in normalized):
        raise ValueError(f"{field_name} must not contain blank values")
    if len(set(normalized)) != len(normalized):
        raise ValueError(f"{field_name} must not contain duplicates")
    return normalized


def _normalize_required_text(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} must not be blank")
    return normalized


class AssetResponse(BaseModel):
    id: str
    sha256: str
    original_name: str
    media_type: str
    width: int
    height: int
    captured_at: datetime | None = None
    size_bytes: int
    processing_status: AssetProcessingStatus = AssetProcessingStatus.PROCESSED
    failure_code: str | None = None
    deduplicated: bool = False


class Citation(BaseModel):
    asset_id: str
    evidence: str = Field(min_length=1, max_length=500)

    @field_validator("asset_id", "evidence")
    @classmethod
    def normalize_text(cls, value: str, info) -> str:
        return _normalize_required_text(value, info.field_name)


class VisualAnswer(BaseModel):
    answer: str = Field(min_length=1)
    confidence: Literal["high", "medium", "low"]
    citations: list[Citation]
    uncertainty: str | None = None

    @field_validator("answer")
    @classmethod
    def normalize_answer(cls, value: str, info) -> str:
        return _normalize_required_text(value, info.field_name)

    @field_validator("uncertainty")
    @classmethod
    def normalize_uncertainty(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class QARequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    asset_ids: list[str] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def normalize_request(self) -> "QARequest":
        self.question = _normalize_required_text(self.question, "question")
        self.asset_ids = _normalize_identifiers(self.asset_ids, "asset_ids")
        return self


class QAResponse(VisualAnswer):
    provider: str
    model: str
    cached: bool
    latency_ms: float


class EventExtractionRequest(BaseModel):
    asset_ids: list[str] = Field(min_length=3, max_length=8)

    @model_validator(mode="after")
    def normalize_asset_ids(self) -> "EventExtractionRequest":
        self.asset_ids = _normalize_identifiers(self.asset_ids, "asset_ids")
        return self


class EventExtractionResponse(BaseModel):
    events: list[EventRecord]
    insufficient_evidence: bool
    uncertainty: str | None = None
    provider: str
    model: str
    prompt_version: str
    extraction_strategy: Literal["direct_event", "grounded_fallback"]
    latency_ms: float


class EventTimelineRequest(BaseModel):
    event_ids: list[str] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def normalize_event_ids(self) -> "EventTimelineRequest":
        self.event_ids = _normalize_identifiers(self.event_ids, "event_ids")
        return self


class TimelineEvent(BaseModel):
    event_ids: list[str] = Field(min_length=1, max_length=100)
    source_ids: list[str] = Field(min_length=1, max_length=100)
    start_time: datetime | None = None
    end_time: datetime | None = None
    timeline_time: datetime | None = None
    time_status: Literal["event_time", "asset_exif", "mixed", "unknown"]
    place_text: str | None = None
    people: list[str]
    activity: str
    visible_facts: list[str]
    uncertain_claims: list[str]
    sequence_edges: list[EventSequenceEdge]
    tags: list[str]
    confidence: float = Field(ge=0, le=1)
    merge_reasons: list[str]


class EventTimelineResponse(BaseModel):
    events: list[TimelineEvent]
    input_event_count: int
    output_event_count: int
    merge_count: int


class DiaryGenerateRequest(BaseModel):
    event_ids: list[str] = Field(min_length=1, max_length=30)
    style: DiaryStyle
    user_input: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def validate_request(self) -> "DiaryGenerateRequest":
        self.event_ids = _normalize_identifiers(self.event_ids, "event_ids")
        if self.user_input is not None:
            self.user_input = self.user_input.strip() or None
        return self


class DiaryRewriteRequest(BaseModel):
    style: DiaryStyle
    user_input: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def normalize_user_input(self) -> "DiaryRewriteRequest":
        if self.user_input is not None:
            self.user_input = self.user_input.strip() or None
        return self


class DiaryEditRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    paragraph_texts: list[str] | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def has_an_edit(self) -> "DiaryEditRequest":
        if not self.model_fields_set:
            raise ValueError("at least one editable field is required")
        if self.title is not None:
            self.title = self.title.strip() or None
        if self.paragraph_texts is not None:
            normalized = [text.strip() for text in self.paragraph_texts]
            if any(not text for text in normalized):
                raise ValueError("paragraph_texts must not contain blank values")
            self.paragraph_texts = normalized
        return self


class DiaryGenerationResponse(BaseModel):
    diary: DiaryRecord
    latency_ms: float


class MemorySearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    start_time: datetime | None = None
    end_time: datetime | None = None
    tags: list[str] = Field(default_factory=list, max_length=20)
    source_ids: list[str] = Field(default_factory=list, max_length=30)
    media_types: list[Literal["image", "video", "document"]] = Field(
        default_factory=list, max_length=3
    )
    use_vector: bool = True

    @model_validator(mode="after")
    def validate_search(self) -> "MemorySearchRequest":
        self.query = self.query.strip()
        if not self.query:
            raise ValueError("query must not be blank")
        if self.start_time and self.end_time:
            start_is_aware = self.start_time.utcoffset() is not None
            end_is_aware = self.end_time.utcoffset() is not None
            if start_is_aware != end_is_aware:
                raise ValueError("start_time and end_time must use the same timezone form")
            if self.end_time < self.start_time:
                raise ValueError("end_time must not be earlier than start_time")
        for field_name in ("tags", "source_ids", "media_types"):
            values = [value.strip() for value in getattr(self, field_name)]
            if any(not value for value in values):
                raise ValueError(f"{field_name} must not contain blank values")
            if len(set(values)) != len(values):
                raise ValueError(f"{field_name} must not contain duplicates")
            setattr(self, field_name, values)
        return self


class MemorySearchResult(BaseModel):
    event: EventRecord
    searchable_text: str
    rrf_score: float
    keyword_rank: int | None = None
    vector_rank: int | None = None


class MemorySearchResponse(BaseModel):
    results: list[MemorySearchResult]
    query: str
    indexed_document_count: int
    vector_backend: str
    vector_used: bool
    degraded: bool
    index_version: str


class MemoryIndexResponse(BaseModel):
    indexed_document_count: int
    added: int
    updated: int
    unchanged: int
    deleted: int
    embedding_model: str
    index_version: str


class MemoryAnswerRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)

    @model_validator(mode="after")
    def normalize_question(self) -> "MemoryAnswerRequest":
        self.question = self.question.strip()
        if not self.question:
            raise ValueError("question must not be blank")
        return self


class MemoryParsedFilters(BaseModel):
    subject: Literal["self"] | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    media_types: list[Literal["image", "video", "document"]] = Field(default_factory=list)
    date_conflict: bool = False


class MemoryAnswerCitation(BaseModel):
    event_id: str
    source_ids: list[str]
    diary_ids: list[str]
    paragraph_ids: list[str]
    event_time: datetime | None = None
    evidence: list[str]


class MemoryAnswerResponse(BaseModel):
    answer: str
    confidence: Literal["high", "medium", "low"]
    insufficient_evidence: bool
    uncertainty: str | None = None
    citations: list[MemoryAnswerCitation]
    parsed_filters: MemoryParsedFilters
    retrieval_query: str
    candidate_event_ids: list[str]
    provider: str
    model: str
    prompt_version: str
    latency_ms: float


class ProviderInfo(BaseModel):
    name: str
    model: str
    base_url: str | None = None
    configured: bool


class ProviderTestResponse(BaseModel):
    ok: bool
    provider: str
    model: str
    detail: str


class HealthResponse(BaseModel):
    status: str
    environment: str


class ErrorResponse(BaseModel):
    code: str
    message: str
    retryable: bool
