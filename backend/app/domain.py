from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class AssetProcessingStatus(StrEnum):
    UPLOADED = "uploaded"
    PROCESSED = "processed"
    FAILED = "failed"


class DiaryStyle(StrEnum):
    NATURAL = "natural"
    DETAILED = "detailed"
    MINIMAL = "minimal"
    ENGLISH = "english"


class JobType(StrEnum):
    EVENT_EXTRACTION = "event_extraction"
    DIARY_GENERATION = "diary_generation"
    MEMORY_INDEX = "memory_index"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


def _normalized_unique(values: list[str], field_name: str) -> list[str]:
    normalized = [value.strip() for value in values]
    if any(not value for value in normalized):
        raise ValueError(f"{field_name} must not contain blank values")
    if len(set(normalized)) != len(normalized):
        raise ValueError(f"{field_name} must not contain duplicates")
    return normalized


def _required_text(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} must not be blank")
    return normalized


class EventSequenceEdge(BaseModel):
    before_source_id: str = Field(min_length=1, max_length=200)
    after_source_id: str = Field(min_length=1, max_length=200)
    basis: Literal["captured_at", "visual_state_transition"]
    evidence: str = Field(min_length=1, max_length=500)

    @field_validator("before_source_id", "after_source_id", "evidence")
    @classmethod
    def normalize_text(cls, value: str, info) -> str:
        return _required_text(value, info.field_name)

    @model_validator(mode="after")
    def validate_distinct_sources(self) -> "EventSequenceEdge":
        if self.before_source_id == self.after_source_id:
            raise ValueError("sequence edge must reference two distinct sources")
        return self


class EventCreate(BaseModel):
    start_time: datetime | None = None
    end_time: datetime | None = None
    source_ids: list[str] = Field(min_length=1, max_length=12)
    place_text: str | None = Field(default=None, max_length=200)
    people: list[str] = Field(default_factory=list, max_length=30)
    activity: str = Field(min_length=1, max_length=500)
    visible_facts: list[str] = Field(min_length=1, max_length=30)
    uncertain_claims: list[str] = Field(default_factory=list, max_length=30)
    sequence_edges: list[EventSequenceEdge] = Field(default_factory=list, max_length=30)
    tags: list[str] = Field(default_factory=list, max_length=30)
    confidence: float = Field(ge=0, le=1)

    @field_validator("source_ids", "people", "visible_facts", "uncertain_claims", "tags")
    @classmethod
    def normalize_string_lists(cls, values: list[str], info) -> list[str]:
        return _normalized_unique(values, info.field_name)

    @field_validator("place_text")
    @classmethod
    def normalize_place(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("activity")
    @classmethod
    def normalize_activity(cls, value: str, info) -> str:
        return _required_text(value, info.field_name)

    @model_validator(mode="after")
    def validate_time_range(self) -> "EventCreate":
        if self.end_time is not None and self.start_time is None:
            raise ValueError("end_time requires start_time")
        if self.start_time is not None and self.end_time is not None:
            start_is_aware = self.start_time.utcoffset() is not None
            end_is_aware = self.end_time.utcoffset() is not None
            if start_is_aware != end_is_aware:
                raise ValueError("start_time and end_time must use the same timezone form")
            if self.end_time < self.start_time:
                raise ValueError("end_time must not be earlier than start_time")
        overlap = set(self.visible_facts) & set(self.uncertain_claims)
        if overlap:
            raise ValueError("visible_facts and uncertain_claims must not overlap")
        source_ids = set(self.source_ids)
        pairs: set[tuple[str, str]] = set()
        adjacency: dict[str, set[str]] = {source_id: set() for source_id in source_ids}
        for edge in self.sequence_edges:
            if edge.before_source_id not in source_ids or edge.after_source_id not in source_ids:
                raise ValueError("sequence edge must reference this event's source_ids")
            pair = (edge.before_source_id, edge.after_source_id)
            if pair in pairs:
                raise ValueError("sequence_edges must not contain duplicate pairs")
            pairs.add(pair)
            adjacency[edge.before_source_id].add(edge.after_source_id)

        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(source_id: str) -> None:
            if source_id in visiting:
                raise ValueError("sequence_edges must be acyclic")
            if source_id in visited:
                return
            visiting.add(source_id)
            for successor in adjacency[source_id]:
                visit(successor)
            visiting.remove(source_id)
            visited.add(source_id)

        for source_id in source_ids:
            visit(source_id)
        return self


class EventRecord(EventCreate):
    id: str
    created_at: datetime
    updated_at: datetime


class EventExtractionOutput(BaseModel):
    events: list[EventCreate] = Field(default_factory=list, max_length=20)
    insufficient_evidence: bool = False
    uncertainty: str | None = Field(default=None, max_length=1000)

    @field_validator("uncertainty")
    @classmethod
    def normalize_uncertainty(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_evidence_state(self) -> "EventExtractionOutput":
        if self.insufficient_evidence and self.events:
            raise ValueError("insufficient evidence output must not contain events")
        if not self.insufficient_evidence and not self.events:
            raise ValueError("successful extraction must contain at least one event")
        if self.insufficient_evidence and not self.uncertainty:
            raise ValueError("insufficient evidence output requires an uncertainty reason")
        return self


class DiaryParagraphCreate(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    event_ids: list[str] = Field(min_length=1, max_length=30)
    source_ids: list[str] = Field(min_length=1, max_length=30)

    @field_validator("event_ids", "source_ids")
    @classmethod
    def normalize_references(cls, values: list[str], info) -> list[str]:
        return _normalized_unique(values, info.field_name)

    @field_validator("text")
    @classmethod
    def normalize_text(cls, value: str, info) -> str:
        return _required_text(value, info.field_name)


class DiaryParagraphRecord(DiaryParagraphCreate):
    id: str
    position: int = Field(ge=0)


class DiaryConflict(BaseModel):
    user_claim: str = Field(min_length=1, max_length=1000)
    event_ids: list[str] = Field(min_length=1, max_length=30)
    explanation: str = Field(min_length=1, max_length=2000)

    @field_validator("event_ids")
    @classmethod
    def normalize_event_ids(cls, values: list[str], info) -> list[str]:
        return _normalized_unique(values, info.field_name)

    @field_validator("user_claim", "explanation")
    @classmethod
    def normalize_conflict_text(cls, value: str, info) -> str:
        return _required_text(value, info.field_name)


class DiaryCreate(BaseModel):
    style: DiaryStyle
    title: str | None = Field(default=None, max_length=200)
    body: str = Field(min_length=1, max_length=50000)
    user_input: str | None = Field(default=None, max_length=5000)
    prompt_version: str = Field(min_length=1, max_length=100)
    provider: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=200)
    paragraphs: list[DiaryParagraphCreate] = Field(min_length=1, max_length=100)
    conflicts: list[DiaryConflict] = Field(default_factory=list, max_length=30)

    @field_validator("title", "user_input")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("body", "prompt_version", "provider", "model")
    @classmethod
    def normalize_required_text(cls, value: str, info) -> str:
        return _required_text(value, info.field_name)


class DiaryRecord(DiaryCreate):
    id: str
    paragraphs: list[DiaryParagraphRecord]
    created_at: datetime
    updated_at: datetime


class DiaryParagraphDraft(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    event_refs: list[int] = Field(min_length=1, max_length=30)

    @field_validator("text")
    @classmethod
    def normalize_text(cls, value: str, info) -> str:
        return _required_text(value, info.field_name)

    @field_validator("event_refs")
    @classmethod
    def event_refs_are_unique(cls, values: list[int]) -> list[int]:
        if len(set(values)) != len(values):
            raise ValueError("event_refs must not contain duplicates")
        return values


class DiaryConflictDraft(BaseModel):
    user_claim: str = Field(min_length=1, max_length=1000)
    event_refs: list[int] = Field(min_length=1, max_length=30)
    explanation: str = Field(min_length=1, max_length=2000)

    @field_validator("user_claim", "explanation")
    @classmethod
    def normalize_text(cls, value: str, info) -> str:
        return _required_text(value, info.field_name)

    @field_validator("event_refs")
    @classmethod
    def event_refs_are_unique(cls, values: list[int]) -> list[int]:
        if len(set(values)) != len(values):
            raise ValueError("event_refs must not contain duplicates")
        return values


class DiaryDraftOutput(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    paragraphs: list[DiaryParagraphDraft] = Field(min_length=1, max_length=100)
    conflicts: list[DiaryConflictDraft] = Field(default_factory=list, max_length=30)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class MemoryAnswerDraft(BaseModel):
    answer: str = Field(min_length=1, max_length=10000)
    confidence: Literal["high", "medium", "low"]
    event_refs: list[int] = Field(default_factory=list, max_length=20)
    insufficient_evidence: bool = False
    uncertainty: str | None = Field(default=None, max_length=2000)

    @field_validator("answer")
    @classmethod
    def normalize_answer(cls, value: str, info) -> str:
        return _required_text(value, info.field_name)

    @field_validator("event_refs")
    @classmethod
    def event_refs_are_unique(cls, values: list[int]) -> list[int]:
        if len(set(values)) != len(values):
            raise ValueError("event_refs must not contain duplicates")
        return values

    @field_validator("uncertainty")
    @classmethod
    def normalize_uncertainty(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_evidence_state(self) -> "MemoryAnswerDraft":
        if self.insufficient_evidence and self.event_refs:
            raise ValueError("insufficient answer must not contain event_refs")
        if not self.insufficient_evidence and not self.event_refs:
            raise ValueError("supported answer requires event_refs")
        if self.insufficient_evidence and not self.uncertainty:
            raise ValueError("insufficient answer requires uncertainty")
        return self


class GenerationJobCreate(BaseModel):
    job_type: JobType
    idempotency_key: str = Field(min_length=1, max_length=200)

    @field_validator("idempotency_key")
    @classmethod
    def normalize_idempotency_key(cls, value: str, info) -> str:
        return _required_text(value, info.field_name)


class GenerationJobRecord(GenerationJobCreate):
    id: str
    status: JobStatus
    result_type: str | None = None
    result_id: str | None = None
    error_code: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    updated_at: datetime
