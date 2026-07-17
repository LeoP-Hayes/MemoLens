import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime

from app.config import Settings
from app.db import Database
from app.domain import EventRecord
from app.retrieval import HashingMultilingualEmbedder, VectorIndexUnavailable
from app.retrieval.vector import build_vector_index
from app.schemas import (
    MemoryIndexResponse,
    MemorySearchRequest,
    MemorySearchResponse,
    MemorySearchResult,
)


@dataclass(frozen=True, slots=True)
class _SyncStats:
    added: int
    updated: int
    unchanged: int
    deleted: int
    index_version: str
    document_count: int


def _comparable_time(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _parse_time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


class MemorySearchService:
    def __init__(self, database: Database, settings: Settings) -> None:
        self.database = database
        self.settings = settings
        self.embedder = HashingMultilingualEmbedder(settings.search_embedding_dimensions)

    def _event_search_times(self, event: EventRecord) -> tuple[datetime | None, datetime | None]:
        if event.start_time is not None:
            return event.start_time, event.end_time
        captured_times = []
        for source_id in event.source_ids:
            asset = self.database.get_asset(source_id)
            if asset and asset.get("captured_at"):
                captured_times.append(datetime.fromisoformat(asset["captured_at"]))
        if not captured_times:
            return None, None
        captured_times.sort(key=_comparable_time)
        return captured_times[0], captured_times[-1]

    def _build_document(self, event: EventRecord) -> dict:
        snippets = self.database.get_event_diary_snippets(event.id)
        start_time, end_time = self._event_search_times(event)
        parts = [
            f"时间: {start_time.isoformat() if start_time else 'unknown'}",
            f"活动: {event.activity}",
            f"可见事实: {'；'.join(event.visible_facts)}",
        ]
        if end_time is not None:
            parts.append(f"结束时间: {end_time.isoformat()}")
        if event.place_text:
            parts.append(f"地点: {event.place_text}")
        if event.people:
            parts.append(f"人物: {'、'.join(event.people)}")
        if event.uncertain_claims:
            parts.append(f"不确定信息: {'；'.join(event.uncertain_claims)}")
        if event.sequence_edges:
            sequence_evidence = "；".join(
                f"{edge.before_source_id} -> {edge.after_source_id} ({edge.basis}: {edge.evidence})"
                for edge in event.sequence_edges
            )
            parts.append(f"顺序证据: {sequence_evidence}")
        if event.tags:
            parts.append(f"标签: {'、'.join(event.tags)}")
        if snippets:
            parts.append(f"日记片段: {'；'.join(snippets)}")
        searchable_text = "\n".join(parts)
        canonical = json.dumps(
            {
                "event": event.model_dump(mode="json"),
                "diary_snippets": snippets,
                "embedding_model": self.embedder.model_id,
                "embedding_dimensions": self.embedder.dimensions,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return {
            "event_id": event.id,
            "searchable_text": searchable_text,
            "fts_text": self.embedder.fts_text(searchable_text),
            "embedding": self.embedder.embed(searchable_text),
            "embedding_model": self.embedder.model_id,
            "content_hash": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            "start_time": start_time.isoformat() if start_time else None,
            "end_time": end_time.isoformat() if end_time else None,
            "tags": event.tags,
            "source_ids": event.source_ids,
        }

    @staticmethod
    def _index_version(documents: list[dict]) -> str:
        manifest = "\n".join(
            f"{document['event_id']}:{document['content_hash']}"
            for document in sorted(documents, key=lambda item: item["event_id"])
        )
        return hashlib.sha256(manifest.encode("utf-8")).hexdigest()[:16]

    def sync(self, *, force: bool = False) -> _SyncStats:
        events = [EventRecord.model_validate(event) for event in self.database.list_events()]
        existing = {
            document["event_id"]: document for document in self.database.list_memory_documents()
        }
        added = 0
        updated = 0
        unchanged = 0
        for event in events:
            document = self._build_document(event)
            previous = existing.get(event.id)
            if not force and previous and previous["content_hash"] == document["content_hash"]:
                unchanged += 1
                continue
            if previous:
                updated += 1
            else:
                added += 1
            self.database.upsert_memory_document(document)
        event_ids = {event.id for event in events}
        deleted = self.database.delete_memory_documents_not_in(event_ids)
        documents = self.database.list_memory_documents()
        return _SyncStats(
            added=added,
            updated=updated,
            unchanged=unchanged,
            deleted=deleted,
            index_version=self._index_version(documents),
            document_count=len(documents),
        )

    def rebuild(self) -> MemoryIndexResponse:
        self.database.clear_memory_documents()
        stats = self.sync(force=True)
        return MemoryIndexResponse(
            indexed_document_count=stats.document_count,
            added=stats.added,
            updated=stats.updated,
            unchanged=stats.unchanged,
            deleted=stats.deleted,
            embedding_model=self.embedder.model_id,
            index_version=stats.index_version,
        )

    def _matches_filters(self, document: dict, request: MemorySearchRequest) -> bool:
        if request.tags and not set(request.tags).issubset(set(document["tags"])):
            return False
        if request.source_ids and not set(request.source_ids).intersection(document["source_ids"]):
            return False
        if request.media_types:
            document_media_types = set()
            for source_id in document["source_ids"]:
                asset = self.database.get_asset(source_id)
                if not asset:
                    continue
                media_type = asset["media_type"]
                if media_type.startswith("image/"):
                    document_media_types.add("image")
                elif media_type.startswith("video/"):
                    document_media_types.add("video")
                else:
                    document_media_types.add("document")
            if not set(request.media_types).intersection(document_media_types):
                return False
        document_time = _parse_time(document.get("start_time"))
        if request.start_time is not None and (
            document_time is None
            or _comparable_time(document_time) < _comparable_time(request.start_time)
        ):
            return False
        return request.end_time is None or (
            document_time is not None
            and _comparable_time(document_time) <= _comparable_time(request.end_time)
        )

    def search(self, request: MemorySearchRequest) -> MemorySearchResponse:
        stats = self.sync()
        documents = self.database.list_memory_documents()
        document_map = {document["event_id"]: document for document in documents}
        allowed_ids = {
            document["event_id"]
            for document in documents
            if self._matches_filters(document, request)
        }

        keyword_ids: list[str] = []
        fts_query = self.embedder.fts_query(request.query)
        if fts_query and allowed_ids:
            keyword_ids = [
                event_id
                for event_id in self.database.keyword_search(fts_query, len(documents))
                if event_id in allowed_ids
            ][: request.top_k * 4]

        vector_ids: list[str] = []
        vector_backend = "disabled"
        vector_used = False
        degraded = False
        if request.use_vector and allowed_ids:
            try:
                vector_index = build_vector_index(self.settings.search_vector_backend, documents)
                vector_backend = vector_index.backend_name
                vector_ids = [
                    hit.event_id
                    for hit in vector_index.search(
                        self.embedder.embed(request.query),
                        request.top_k * 4,
                        allowed_ids,
                    )
                    if hit.score > 0
                ]
                vector_used = True
            except (VectorIndexUnavailable, ImportError, RuntimeError):
                vector_backend = "unavailable"
                degraded = True

        keyword_rank = {event_id: rank for rank, event_id in enumerate(keyword_ids, start=1)}
        vector_rank = {event_id: rank for rank, event_id in enumerate(vector_ids, start=1)}
        scores: dict[str, float] = {}
        for ranks in (keyword_rank, vector_rank):
            for event_id, rank in ranks.items():
                scores[event_id] = scores.get(event_id, 0.0) + 1.0 / (
                    self.settings.search_rrf_k + rank
                )
        ranked_ids = sorted(
            scores,
            key=lambda event_id: (
                -scores[event_id],
                min(
                    keyword_rank.get(event_id, 10**9),
                    vector_rank.get(event_id, 10**9),
                ),
                event_id,
            ),
        )[: request.top_k]
        results = []
        for event_id in ranked_ids:
            stored_event = self.database.get_event(event_id)
            if stored_event is None:
                continue
            results.append(
                MemorySearchResult(
                    event=EventRecord.model_validate(stored_event),
                    searchable_text=document_map[event_id]["searchable_text"],
                    rrf_score=scores[event_id],
                    keyword_rank=keyword_rank.get(event_id),
                    vector_rank=vector_rank.get(event_id),
                )
            )
        return MemorySearchResponse(
            results=results,
            query=request.query,
            indexed_document_count=stats.document_count,
            vector_backend=vector_backend,
            vector_used=vector_used,
            degraded=degraded,
            index_version=stats.index_version,
        )
