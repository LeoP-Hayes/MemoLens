from datetime import datetime
from pathlib import Path

import pytest

from app.domain import DiaryCreate, DiaryParagraphCreate, DiaryStyle, EventCreate
from app.retrieval.vector import VectorIndexUnavailable
from app.services.memory import MemorySearchService


def _insert_asset(database, asset_id: str, captured_at: str | None) -> None:
    database.insert_asset(
        {
            "id": asset_id,
            "sha256": f"sha-{asset_id}",
            "original_name": f"{asset_id}.jpg",
            "media_type": "image/jpeg",
            "original_path": str(Path("/tmp") / f"{asset_id}.jpg"),
            "processed_path": str(Path("/tmp") / f"{asset_id}-processed.jpg"),
            "width": 100,
            "height": 100,
            "captured_at": captured_at,
            "size_bytes": 100,
            "processing_status": "processed",
            "failure_code": None,
            "created_at": "2026-07-12T08:00:00+00:00",
        }
    )


def _insert_event(
    database,
    event_id: str,
    asset_id: str,
    *,
    activity: str,
    fact: str,
    tags: list[str],
    start_time: str | None,
) -> str:
    event = EventCreate(
        start_time=datetime.fromisoformat(start_time) if start_time else None,
        source_ids=[asset_id],
        activity=activity,
        visible_facts=[fact],
        uncertain_claims=[],
        tags=tags,
        confidence=0.9,
    )
    payload = event.model_dump(mode="json")
    payload["id"] = event_id
    return database.insert_event(payload)


def _seed_memories(client):
    database = client.app.state.database
    _insert_asset(database, "asset_coffee", "2026-07-12T09:00:00+00:00")
    _insert_asset(database, "asset_hiking", "2026-07-12T15:00:00+00:00")
    _insert_asset(database, "asset_reading", None)
    coffee_id = _insert_event(
        database,
        "evt_coffee",
        "asset_coffee",
        activity="练习手冲咖啡",
        fact="将热水缓慢倒入咖啡粉",
        tags=["咖啡", "室内"],
        start_time="2026-07-12T09:00:00+00:00",
    )
    hiking_id = _insert_event(
        database,
        "evt_hiking",
        "asset_hiking",
        activity="在公园徒步",
        fact="道路两侧可以看到树木",
        tags=["户外", "运动"],
        start_time="2026-07-12T15:00:00+00:00",
    )
    reading_id = _insert_event(
        database,
        "evt_reading",
        "asset_reading",
        activity="阅读技术论文",
        fact="桌面上放着论文和笔记本",
        tags=["学习"],
        start_time=None,
    )
    diary = DiaryCreate(
        style=DiaryStyle.NATURAL,
        title="咖啡练习",
        body="今天练习了拉花。",
        prompt_version="diary_natural_v1",
        provider="mock",
        model="mock",
        paragraphs=[
            DiaryParagraphCreate(
                text="今天练习了手冲咖啡和拉花。",
                event_ids=[coffee_id],
                source_ids=["asset_coffee"],
            )
        ],
    )
    database.insert_diary(diary.model_dump(mode="json"))
    return coffee_id, hiking_id, reading_id


def test_hybrid_search_indexes_event_and_diary_text(client):
    coffee_id, _, _ = _seed_memories(client)

    response = client.post(
        "/api/v1/memory/search",
        json={"query": "拉花咖啡", "top_k": 3},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["results"][0]["event"]["id"] == coffee_id
    assert "日记片段: 今天练习了手冲咖啡和拉花。" in body["results"][0]["searchable_text"]
    assert body["results"][0]["keyword_rank"] is not None
    assert body["results"][0]["vector_rank"] is not None
    assert body["vector_backend"] == "python_cosine"
    assert body["vector_used"] is True
    assert body["degraded"] is False
    assert body["indexed_document_count"] == 3


def test_memory_events_browse_returns_latest_first_with_sources(client):
    coffee_id, hiking_id, _ = _seed_memories(client)

    response = client.get("/api/v1/memory/events")

    assert response.status_code == 200
    events = response.json()
    assert events[0]["id"] == "evt_reading"
    hiking = next(event for event in events if event["id"] == hiking_id)
    assert hiking["source_ids"] == ["asset_hiking"]
    assert any(event["id"] == coffee_id for event in events)


def test_search_applies_tag_source_and_date_filters(client):
    _, hiking_id, _ = _seed_memories(client)

    response = client.post(
        "/api/v1/memory/search",
        json={
            "query": "咖啡 徒步",
            "tags": ["户外"],
            "source_ids": ["asset_hiking"],
            "start_time": "2026-07-12T12:00:00Z",
            "end_time": "2026-07-12T18:00:00Z",
        },
    )

    assert response.status_code == 200
    assert [item["event"]["id"] for item in response.json()["results"]] == [hiking_id]


def test_date_filter_excludes_unknown_time_events(client):
    _seed_memories(client)

    response = client.post(
        "/api/v1/memory/search",
        json={
            "query": "阅读论文",
            "start_time": "2026-07-12T00:00:00Z",
            "end_time": "2026-07-13T00:00:00Z",
        },
    )

    assert response.status_code == 200
    assert all(item["event"]["id"] != "evt_reading" for item in response.json()["results"])


def test_index_rebuild_is_reproducible(client):
    _seed_memories(client)

    first = client.post("/api/v1/memory/index/rebuild")
    second = client.post("/api/v1/memory/index/rebuild")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["indexed_document_count"] == 3
    assert first.json()["added"] == 3
    assert second.json()["added"] == 3
    assert first.json()["index_version"] == second.json()["index_version"]
    assert first.json()["embedding_model"] == "hashing_multilingual_v1"


def test_sync_updates_changed_events_and_removes_deleted_events(client):
    coffee_id, _, _ = _seed_memories(client)
    database = client.app.state.database
    service = MemorySearchService(database, client.app.state.settings)
    initial = service.sync()
    assert initial.added == 3

    stored = database.get_event(coffee_id)
    stored["activity"] = "整理机器学习实验记录"
    stored["visible_facts"] = ["笔记本上写有模型评测结果"]
    stored["tags"] = ["学习", "机器学习"]
    database.update_event(coffee_id, stored)
    updated = service.sync()

    assert updated.updated == 1
    new_result = client.post("/api/v1/memory/search", json={"query": "机器学习实验"}).json()
    assert new_result["results"][0]["event"]["id"] == coffee_id
    indexed_coffee = next(
        document
        for document in database.list_memory_documents()
        if document["event_id"] == coffee_id
    )
    assert "热水缓慢倒入咖啡粉" not in indexed_coffee["searchable_text"]
    assert "机器学习实验记录" in indexed_coffee["searchable_text"]

    database.delete_event("evt_reading")
    deleted = service.sync()
    assert deleted.deleted == 1
    assert deleted.document_count == 2
    with database.connect() as connection:
        orphan_count = connection.execute(
            """
            SELECT COUNT(*) count FROM memory_documents_fts
            WHERE event_id = 'evt_reading'
            """
        ).fetchone()["count"]
    assert orphan_count == 0


def test_sync_refreshes_document_after_diary_edit(client):
    coffee_id, _, _ = _seed_memories(client)
    database = client.app.state.database
    service = MemorySearchService(database, client.app.state.settings)
    service.sync()
    with database.connect() as connection:
        diary_id = connection.execute("SELECT id FROM diaries").fetchone()["id"]
    diary = database.get_diary(diary_id)
    diary["paragraphs"][0]["text"] = "今天尝试了冰滴咖啡。"
    diary["body"] = "今天尝试了冰滴咖啡。"
    database.update_diary(diary_id, diary)

    stats = service.sync()
    response = client.post("/api/v1/memory/search", json={"query": "冰滴", "use_vector": False})

    assert stats.updated == 1
    assert response.status_code == 200
    assert response.json()["results"][0]["event"]["id"] == coffee_id
    assert "冰滴咖啡" in response.json()["results"][0]["searchable_text"]


def test_vector_failure_degrades_to_fts5(client, monkeypatch):
    coffee_id, _, _ = _seed_memories(client)

    def unavailable(*args, **kwargs):
        raise VectorIndexUnavailable("test vector outage")

    monkeypatch.setattr("app.services.memory.build_vector_index", unavailable)
    response = client.post("/api/v1/memory/search", json={"query": "手冲咖啡", "use_vector": True})

    assert response.status_code == 200
    body = response.json()
    assert body["results"][0]["event"]["id"] == coffee_id
    assert body["vector_backend"] == "unavailable"
    assert body["vector_used"] is False
    assert body["degraded"] is True
    assert body["results"][0]["keyword_rank"] == 1
    assert body["results"][0]["vector_rank"] is None


def test_search_can_disable_vector_without_marking_degraded(client):
    coffee_id, _, _ = _seed_memories(client)

    body = client.post(
        "/api/v1/memory/search",
        json={"query": "手冲咖啡", "use_vector": False},
    ).json()

    assert body["results"][0]["event"]["id"] == coffee_id
    assert body["vector_backend"] == "disabled"
    assert body["vector_used"] is False
    assert body["degraded"] is False


@pytest.mark.parametrize(
    "payload",
    [
        {"query": "  "},
        {"query": "咖啡", "start_time": "2026-07-13", "end_time": "2026-07-12"},
        {
            "query": "咖啡",
            "start_time": "2026-07-12T00:00:00Z",
            "end_time": "2026-07-13T00:00:00",
        },
        {"query": "咖啡", "tags": ["咖啡", "咖啡"]},
    ],
)
def test_search_rejects_invalid_requests(client, payload):
    response = client.post("/api/v1/memory/search", json=payload)
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"
