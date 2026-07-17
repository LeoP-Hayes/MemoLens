from dataclasses import dataclass

from app.prompts.diary_detailed_v2 import REPAIR_PROMPT as DIARY_DETAILED_REPAIR_V2
from app.prompts.diary_detailed_v2 import SYSTEM_PROMPT as DIARY_DETAILED_SYSTEM_V2
from app.prompts.diary_english_v3 import REPAIR_PROMPT as DIARY_ENGLISH_REPAIR_V3
from app.prompts.diary_english_v3 import SYSTEM_PROMPT as DIARY_ENGLISH_SYSTEM_V3
from app.prompts.diary_minimal_v3 import REPAIR_PROMPT as DIARY_MINIMAL_REPAIR_V3
from app.prompts.diary_minimal_v3 import SYSTEM_PROMPT as DIARY_MINIMAL_SYSTEM_V3
from app.prompts.diary_natural_v3 import REPAIR_PROMPT as DIARY_NATURAL_REPAIR_V3
from app.prompts.diary_natural_v3 import SYSTEM_PROMPT as DIARY_NATURAL_SYSTEM_V3
from app.prompts.event_extraction_v1 import (
    REPAIR_PROMPT as REPAIR_PROMPT_V1,
)
from app.prompts.event_extraction_v1 import (
    SYSTEM_PROMPT as SYSTEM_PROMPT_V1,
)
from app.prompts.event_extraction_v2 import (
    REPAIR_PROMPT as REPAIR_PROMPT_V2,
)
from app.prompts.event_extraction_v2 import (
    SYSTEM_PROMPT as SYSTEM_PROMPT_V2,
)
from app.prompts.event_extraction_v3 import (
    EVIDENCE_RECHECK_PROMPT as EVIDENCE_RECHECK_PROMPT_V3,
)
from app.prompts.event_extraction_v3 import (
    REPAIR_PROMPT as REPAIR_PROMPT_V3,
)
from app.prompts.event_extraction_v3 import (
    SYSTEM_PROMPT as SYSTEM_PROMPT_V3,
)
from app.prompts.event_extraction_v4 import (
    EVIDENCE_RECHECK_PROMPT as EVIDENCE_RECHECK_PROMPT_V4,
)
from app.prompts.event_extraction_v4 import (
    REPAIR_PROMPT as REPAIR_PROMPT_V4,
)
from app.prompts.event_extraction_v4 import (
    SYSTEM_PROMPT as SYSTEM_PROMPT_V4,
)
from app.prompts.event_extraction_v5 import (
    GROUNDED_FALLBACK_PROMPT as GROUNDED_FALLBACK_PROMPT_V5,
)
from app.prompts.event_extraction_v5 import (
    REPAIR_PROMPT as REPAIR_PROMPT_V5,
)
from app.prompts.event_extraction_v5 import (
    SYSTEM_PROMPT as SYSTEM_PROMPT_V5,
)
from app.prompts.event_extraction_v6 import (
    GROUNDED_FALLBACK_PROMPT as GROUNDED_FALLBACK_PROMPT_V6,
)
from app.prompts.event_extraction_v6 import (
    REPAIR_PROMPT as REPAIR_PROMPT_V6,
)
from app.prompts.event_extraction_v6 import (
    SYSTEM_PROMPT as SYSTEM_PROMPT_V6,
)
from app.prompts.event_extraction_v7 import (
    GROUNDED_FALLBACK_PROMPT as GROUNDED_FALLBACK_PROMPT_V7,
)
from app.prompts.event_extraction_v7 import REPAIR_PROMPT as REPAIR_PROMPT_V7
from app.prompts.event_extraction_v7 import SYSTEM_PROMPT as SYSTEM_PROMPT_V7
from app.prompts.memory_answer_v1 import REPAIR_PROMPT as MEMORY_ANSWER_REPAIR_V1
from app.prompts.memory_answer_v1 import SYSTEM_PROMPT as MEMORY_ANSWER_SYSTEM_V1
from app.prompts.memory_answer_v2 import REPAIR_PROMPT as MEMORY_ANSWER_REPAIR_V2
from app.prompts.memory_answer_v2 import SYSTEM_PROMPT as MEMORY_ANSWER_SYSTEM_V2


@dataclass(frozen=True, slots=True)
class EventExtractionPrompt:
    version: str
    system: str
    repair: str
    evidence_recheck: str | None = None
    grounded_fallback: str | None = None


@dataclass(frozen=True, slots=True)
class DiaryWritingPrompt:
    version: str
    style: str
    system: str
    repair: str


@dataclass(frozen=True, slots=True)
class MemoryAnswerPrompt:
    version: str
    system: str
    repair: str


_EVENT_EXTRACTION_PROMPTS = {
    "event_extraction_v1": EventExtractionPrompt(
        version="event_extraction_v1",
        system=SYSTEM_PROMPT_V1,
        repair=REPAIR_PROMPT_V1,
    ),
    "event_extraction_v2": EventExtractionPrompt(
        version="event_extraction_v2",
        system=SYSTEM_PROMPT_V2,
        repair=REPAIR_PROMPT_V2,
    ),
    "event_extraction_v3": EventExtractionPrompt(
        version="event_extraction_v3",
        system=SYSTEM_PROMPT_V3,
        repair=REPAIR_PROMPT_V3,
        evidence_recheck=EVIDENCE_RECHECK_PROMPT_V3,
    ),
    "event_extraction_v4": EventExtractionPrompt(
        version="event_extraction_v4",
        system=SYSTEM_PROMPT_V4,
        repair=REPAIR_PROMPT_V4,
        evidence_recheck=EVIDENCE_RECHECK_PROMPT_V4,
    ),
    "event_extraction_v5": EventExtractionPrompt(
        version="event_extraction_v5",
        system=SYSTEM_PROMPT_V5,
        repair=REPAIR_PROMPT_V5,
        grounded_fallback=GROUNDED_FALLBACK_PROMPT_V5,
    ),
    "event_extraction_v6": EventExtractionPrompt(
        version="event_extraction_v6",
        system=SYSTEM_PROMPT_V6,
        repair=REPAIR_PROMPT_V6,
        grounded_fallback=GROUNDED_FALLBACK_PROMPT_V6,
    ),
    "event_extraction_v7": EventExtractionPrompt(
        version="event_extraction_v7",
        system=SYSTEM_PROMPT_V7,
        repair=REPAIR_PROMPT_V7,
        grounded_fallback=GROUNDED_FALLBACK_PROMPT_V7,
    ),
}

_DIARY_WRITING_PROMPTS = {
    "natural": DiaryWritingPrompt(
        version="diary_natural_v3",
        style="natural",
        system=DIARY_NATURAL_SYSTEM_V3,
        repair=DIARY_NATURAL_REPAIR_V3,
    ),
    "detailed": DiaryWritingPrompt(
        version="diary_detailed_v2",
        style="detailed",
        system=DIARY_DETAILED_SYSTEM_V2,
        repair=DIARY_DETAILED_REPAIR_V2,
    ),
    "minimal": DiaryWritingPrompt(
        version="diary_minimal_v3",
        style="minimal",
        system=DIARY_MINIMAL_SYSTEM_V3,
        repair=DIARY_MINIMAL_REPAIR_V3,
    ),
    "english": DiaryWritingPrompt(
        version="diary_english_v3",
        style="english",
        system=DIARY_ENGLISH_SYSTEM_V3,
        repair=DIARY_ENGLISH_REPAIR_V3,
    ),
}

_MEMORY_ANSWER_PROMPTS = {
    "memory_answer_v1": MemoryAnswerPrompt(
        version="memory_answer_v1",
        system=MEMORY_ANSWER_SYSTEM_V1,
        repair=MEMORY_ANSWER_REPAIR_V1,
    ),
    "memory_answer_v2": MemoryAnswerPrompt(
        version="memory_answer_v2",
        system=MEMORY_ANSWER_SYSTEM_V2,
        repair=MEMORY_ANSWER_REPAIR_V2,
    ),
}


def get_event_extraction_prompt(version: str) -> EventExtractionPrompt:
    try:
        return _EVENT_EXTRACTION_PROMPTS[version]
    except KeyError as exc:
        raise ValueError(f"unknown event extraction prompt version: {version}") from exc


def get_diary_writing_prompt(style: str) -> DiaryWritingPrompt:
    try:
        return _DIARY_WRITING_PROMPTS[style]
    except KeyError as exc:
        raise ValueError(f"unknown diary style: {style}") from exc


def get_memory_answer_prompt(version: str = "memory_answer_v2") -> MemoryAnswerPrompt:
    try:
        return _MEMORY_ANSWER_PROMPTS[version]
    except KeyError as exc:
        raise ValueError(f"unknown memory answer prompt version: {version}") from exc


__all__ = [
    "DiaryWritingPrompt",
    "EventExtractionPrompt",
    "MemoryAnswerPrompt",
    "get_diary_writing_prompt",
    "get_event_extraction_prompt",
    "get_memory_answer_prompt",
]
