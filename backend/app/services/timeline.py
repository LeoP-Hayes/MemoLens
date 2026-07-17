import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.db import Database
from app.domain import EventRecord, EventSequenceEdge
from app.errors import AppError
from app.schemas import EventTimelineRequest, EventTimelineResponse, TimelineEvent

MERGE_TIME_WINDOW_SECONDS = 30 * 60
MIN_SHARED_ASSET_SIMILARITY = 0.25
MIN_TIME_WINDOW_SIMILARITY = 0.55


@dataclass
class _Candidate:
    event: TimelineEvent
    input_position: int
    upload_time: datetime


def _ordered_unique(*groups: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for value in group:
            if value not in seen:
                seen.add(value)
                result.append(value)
    return result


def _ordered_unique_edges(*groups: list[EventSequenceEdge]) -> list[EventSequenceEdge]:
    result: list[EventSequenceEdge] = []
    seen: set[tuple[str, str]] = set()
    for group in groups:
        for edge in group:
            pair = (edge.before_source_id, edge.after_source_id)
            if pair not in seen:
                seen.add(pair)
                result.append(edge)
    return result


def _comparable_time(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _earliest(values: list[datetime]) -> datetime | None:
    return min(values, key=_comparable_time) if values else None


def _latest(values: list[datetime]) -> datetime | None:
    return max(values, key=_comparable_time) if values else None


def _text_tokens(value: str) -> set[str]:
    normalized = value.casefold().strip()
    words = set(re.findall(r"[a-z0-9]+", normalized))
    chinese = "".join(re.findall(r"[\u4e00-\u9fff]", normalized))
    if len(chinese) == 1:
        words.add(chinese)
    else:
        words.update(chinese[index : index + 2] for index in range(len(chinese) - 1))
    return words


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def _semantic_similarity(left: TimelineEvent, right: TimelineEvent) -> float:
    activity = _jaccard(_text_tokens(left.activity), _text_tokens(right.activity))
    facts = _jaccard(
        _text_tokens(" ".join(left.visible_facts)),
        _text_tokens(" ".join(right.visible_facts)),
    )
    tag_overlap = bool(set(left.tags) & set(right.tags))
    tag_boost = 0.2 if tag_overlap else 0.0
    return min(1.0, max(activity, facts) + tag_boost)


def _merge_decision(left: TimelineEvent, right: TimelineEvent) -> tuple[bool, list[str]]:
    if (
        left.place_text
        and right.place_text
        and left.place_text.casefold() != right.place_text.casefold()
    ):
        return False, []

    shared_assets = [source_id for source_id in left.source_ids if source_id in right.source_ids]
    similarity = _semantic_similarity(left, right)
    reasons = [f"semantic_similarity:{similarity:.2f}"]

    time_distance: float | None = None
    if left.timeline_time is not None and right.timeline_time is not None:
        time_distance = abs(
            (
                _comparable_time(left.timeline_time) - _comparable_time(right.timeline_time)
            ).total_seconds()
        )
        reasons.append(f"time_distance_seconds:{int(time_distance)}")

    if shared_assets and similarity >= MIN_SHARED_ASSET_SIMILARITY:
        reasons.insert(0, f"shared_assets:{','.join(shared_assets)}")
        return True, reasons
    if (
        time_distance is not None
        and time_distance <= MERGE_TIME_WINDOW_SECONDS
        and similarity >= MIN_TIME_WINDOW_SIMILARITY
    ):
        reasons.insert(0, f"time_window_seconds:{MERGE_TIME_WINDOW_SECONDS}")
        return True, reasons
    return False, []


def _merged_time_status(left: TimelineEvent, right: TimelineEvent) -> str:
    statuses = {left.time_status, right.time_status}
    if statuses == {"unknown"}:
        return "unknown"
    if len(statuses) == 1:
        return statuses.pop()
    return "mixed"


def _merge_events(left: TimelineEvent, right: TimelineEvent, reasons: list[str]) -> TimelineEvent:
    start_times = [value for value in (left.start_time, right.start_time) if value is not None]
    end_candidates = [value for value in (left.end_time, right.end_time) if value is not None]
    timeline_times = [
        value for value in (left.timeline_time, right.timeline_time) if value is not None
    ]
    preferred_activity = max(
        (left, right), key=lambda item: (item.confidence, len(item.activity))
    ).activity
    return TimelineEvent(
        event_ids=_ordered_unique(left.event_ids, right.event_ids),
        source_ids=_ordered_unique(left.source_ids, right.source_ids),
        start_time=_earliest(start_times),
        end_time=_latest(end_candidates),
        timeline_time=_earliest(timeline_times),
        time_status=_merged_time_status(left, right),
        place_text=left.place_text or right.place_text,
        people=_ordered_unique(left.people, right.people),
        activity=preferred_activity,
        visible_facts=_ordered_unique(left.visible_facts, right.visible_facts),
        uncertain_claims=_ordered_unique(left.uncertain_claims, right.uncertain_claims),
        sequence_edges=_ordered_unique_edges(left.sequence_edges, right.sequence_edges),
        tags=_ordered_unique(left.tags, right.tags),
        confidence=min(left.confidence, right.confidence),
        merge_reasons=_ordered_unique(left.merge_reasons, right.merge_reasons, reasons),
    )


class EventTimelineService:
    def __init__(self, database: Database) -> None:
        self.database = database

    @staticmethod
    def _asset_datetime(asset: dict[str, Any], field: str) -> datetime | None:
        value = asset.get(field)
        return datetime.fromisoformat(value) if value else None

    def _candidate(self, event_id: str, input_position: int) -> _Candidate:
        stored = self.database.get_event(event_id)
        if stored is None:
            raise AppError(404, "event_not_found", f"事件不存在：{event_id}", False)
        record = EventRecord.model_validate(stored)
        assets = [self.database.get_asset(source_id) for source_id in record.source_ids]
        if any(asset is None for asset in assets):
            raise RuntimeError(f"event contains missing asset reference: {event_id}")
        asset_rows = [asset for asset in assets if asset is not None]
        captured_times = [
            value
            for asset in asset_rows
            if (value := self._asset_datetime(asset, "captured_at")) is not None
        ]
        upload_times = [
            value
            for asset in asset_rows
            if (value := self._asset_datetime(asset, "created_at")) is not None
        ]
        if record.start_time is not None:
            timeline_time = record.start_time
            time_status = "event_time"
        elif captured_times:
            timeline_time = _earliest(captured_times)
            time_status = "asset_exif"
        else:
            timeline_time = None
            time_status = "unknown"
        upload_time = _earliest(upload_times) or record.created_at
        return _Candidate(
            event=TimelineEvent(
                event_ids=[record.id],
                source_ids=record.source_ids,
                start_time=record.start_time,
                end_time=record.end_time,
                timeline_time=timeline_time,
                time_status=time_status,
                place_text=record.place_text,
                people=record.people,
                activity=record.activity,
                visible_facts=record.visible_facts,
                uncertain_claims=record.uncertain_claims,
                sequence_edges=record.sequence_edges,
                tags=record.tags,
                confidence=record.confidence,
                merge_reasons=[],
            ),
            input_position=input_position,
            upload_time=upload_time,
        )

    @staticmethod
    def _sort_key(candidate: _Candidate) -> tuple[int, datetime, int]:
        if candidate.event.timeline_time is not None:
            return (0, _comparable_time(candidate.event.timeline_time), candidate.input_position)
        return (1, _comparable_time(candidate.upload_time), candidate.input_position)

    def build(self, request: EventTimelineRequest) -> EventTimelineResponse:
        candidates = sorted(
            (
                self._candidate(event_id, position)
                for position, event_id in enumerate(request.event_ids)
            ),
            key=self._sort_key,
        )
        timeline: list[TimelineEvent] = []
        for candidate in candidates:
            best_index: int | None = None
            best_reasons: list[str] = []
            best_similarity = -1.0
            for index, existing in enumerate(timeline):
                should_merge, reasons = _merge_decision(existing, candidate.event)
                if not should_merge:
                    continue
                similarity = float(
                    next(
                        reason.split(":", 1)[1]
                        for reason in reasons
                        if reason.startswith("semantic")
                    )
                )
                if similarity > best_similarity:
                    best_index = index
                    best_reasons = reasons
                    best_similarity = similarity
            if best_index is None:
                timeline.append(candidate.event)
            else:
                timeline[best_index] = _merge_events(
                    timeline[best_index], candidate.event, best_reasons
                )

        timeline.sort(
            key=lambda event: (
                0 if event.timeline_time is not None else 1,
                _comparable_time(event.timeline_time)
                if event.timeline_time is not None
                else datetime.max.replace(tzinfo=UTC),
            )
        )
        return EventTimelineResponse(
            events=timeline,
            input_event_count=len(request.event_ids),
            output_event_count=len(timeline),
            merge_count=len(request.event_ids) - len(timeline),
        )
