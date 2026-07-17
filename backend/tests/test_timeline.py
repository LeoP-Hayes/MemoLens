from datetime import UTC, datetime
from pathlib import Path

from app.db import Database


def _insert_asset(
    database: Database,
    asset_id: str,
    *,
    captured_at: str | None,
    created_at: str,
) -> None:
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
            "created_at": created_at,
        }
    )


def _insert_event(
    database: Database,
    event_id: str,
    source_ids: list[str],
    activity: str,
    *,
    visible_facts: list[str] | None = None,
    tags: list[str] | None = None,
    start_time: str | None = None,
    place_text: str | None = None,
    confidence: float = 0.8,
) -> str:
    return database.insert_event(
        {
            "id": event_id,
            "start_time": start_time,
            "end_time": None,
            "source_ids": source_ids,
            "place_text": place_text,
            "people": [],
            "activity": activity,
            "visible_facts": visible_facts or [activity],
            "uncertain_claims": [],
            "tags": tags or [],
            "confidence": confidence,
        }
    )


def test_timeline_sorts_cross_midnight_and_keeps_unknown_upload_order(client):
    database = client.app.state.database
    _insert_asset(
        database,
        "asset_before_midnight",
        captured_at="2026-07-11T23:58:00+00:00",
        created_at="2026-07-12T08:00:00+00:00",
    )
    _insert_asset(
        database,
        "asset_after_midnight",
        captured_at="2026-07-12T00:03:00+00:00",
        created_at="2026-07-12T08:01:00+00:00",
    )
    _insert_asset(
        database,
        "asset_unknown_first",
        captured_at=None,
        created_at="2026-07-12T08:02:00+00:00",
    )
    _insert_asset(
        database,
        "asset_unknown_second",
        captured_at=None,
        created_at="2026-07-12T08:03:00+00:00",
    )
    _insert_event(database, "evt_before", ["asset_before_midnight"], "watching sunset")
    _insert_event(database, "evt_after", ["asset_after_midnight"], "eating breakfast")
    _insert_event(database, "evt_unknown_first", ["asset_unknown_first"], "reading a book")
    _insert_event(database, "evt_unknown_second", ["asset_unknown_second"], "watering plants")

    response = client.post(
        "/api/v1/events/timeline",
        json={
            "event_ids": [
                "evt_unknown_second",
                "evt_after",
                "evt_unknown_first",
                "evt_before",
            ]
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["event_ids"] for item in body["events"]] == [
        ["evt_before"],
        ["evt_after"],
        ["evt_unknown_first"],
        ["evt_unknown_second"],
    ]
    assert [item["time_status"] for item in body["events"]] == [
        "asset_exif",
        "asset_exif",
        "unknown",
        "unknown",
    ]
    assert body["merge_count"] == 0


def test_timeline_prefers_explicit_event_time_over_asset_exif(client):
    database = client.app.state.database
    _insert_asset(
        database,
        "asset_explicit",
        captured_at="2026-07-12T12:00:00+00:00",
        created_at="2026-07-12T12:01:00+00:00",
    )
    _insert_event(
        database,
        "evt_explicit",
        ["asset_explicit"],
        "morning walk",
        start_time="2026-07-12T08:00:00+00:00",
    )

    body = client.post("/api/v1/events/timeline", json={"event_ids": ["evt_explicit"]}).json()

    assert body["events"][0]["timeline_time"] == "2026-07-12T08:00:00Z"
    assert body["events"][0]["time_status"] == "event_time"


def test_timeline_merges_duplicate_image_events_and_preserves_evidence(client, jpeg_bytes):
    first = client.post(
        "/api/v1/assets", files={"file": ("first.jpg", jpeg_bytes, "image/jpeg")}
    ).json()
    duplicate = client.post(
        "/api/v1/assets", files={"file": ("duplicate.jpg", jpeg_bytes, "image/jpeg")}
    ).json()
    assert duplicate["id"] == first["id"]
    assert duplicate["deduplicated"] is True

    database = client.app.state.database
    _insert_asset(
        database,
        "asset_extra_evidence",
        captured_at=None,
        created_at=datetime.now(UTC).isoformat(),
    )
    _insert_event(
        database,
        "evt_grind_1",
        [first["id"]],
        "Grinding coffee beans",
        visible_facts=["Coffee beans are in a grinder"],
        tags=["coffee"],
        confidence=0.9,
    )
    _insert_event(
        database,
        "evt_grind_2",
        [first["id"], "asset_extra_evidence"],
        "Coffee beans are being ground",
        visible_facts=["A grinder contains coffee beans"],
        tags=["coffee", "preparation"],
        confidence=0.7,
    )

    response = client.post(
        "/api/v1/events/timeline",
        json={"event_ids": ["evt_grind_1", "evt_grind_2"]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["input_event_count"] == 2
    assert body["output_event_count"] == 1
    assert body["merge_count"] == 1
    event = body["events"][0]
    assert event["event_ids"] == ["evt_grind_1", "evt_grind_2"]
    assert event["source_ids"] == [first["id"], "asset_extra_evidence"]
    assert event["confidence"] == 0.7
    assert any(reason.startswith("shared_assets:") for reason in event["merge_reasons"])
    assert any(reason.startswith("semantic_similarity:") for reason in event["merge_reasons"])


def test_timeline_merges_similar_nearby_events_without_shared_assets(client):
    database = client.app.state.database
    _insert_asset(
        database,
        "asset_pour_1",
        captured_at="2026-07-12T09:00:00+00:00",
        created_at="2026-07-12T09:20:00+00:00",
    )
    _insert_asset(
        database,
        "asset_pour_2",
        captured_at="2026-07-12T09:10:00+00:00",
        created_at="2026-07-12T09:21:00+00:00",
    )
    _insert_event(
        database,
        "evt_pour_1",
        ["asset_pour_1"],
        "Pouring milk into coffee",
        tags=["coffee"],
    )
    _insert_event(
        database,
        "evt_pour_2",
        ["asset_pour_2"],
        "Pouring milk into a coffee cup",
        tags=["coffee"],
    )

    body = client.post(
        "/api/v1/events/timeline",
        json={"event_ids": ["evt_pour_1", "evt_pour_2"]},
    ).json()

    assert body["merge_count"] == 1
    assert body["events"][0]["source_ids"] == ["asset_pour_1", "asset_pour_2"]
    assert "time_window_seconds:1800" in body["events"][0]["merge_reasons"]


def test_timeline_does_not_merge_conflicting_descriptions_with_shared_asset(client):
    database = client.app.state.database
    _insert_asset(
        database,
        "asset_conflict",
        captured_at="2026-07-12T10:00:00+00:00",
        created_at="2026-07-12T10:01:00+00:00",
    )
    _insert_event(
        database,
        "evt_coffee",
        ["asset_conflict"],
        "Grinding coffee beans",
        visible_facts=["A coffee grinder is visible"],
        tags=["coffee"],
    )
    _insert_event(
        database,
        "evt_walk",
        ["asset_conflict"],
        "Walking through a city park",
        visible_facts=["A person walks beside trees"],
        tags=["outdoors"],
    )

    body = client.post(
        "/api/v1/events/timeline",
        json={"event_ids": ["evt_coffee", "evt_walk"]},
    ).json()

    assert body["merge_count"] == 0
    assert [event["event_ids"] for event in body["events"]] == [
        ["evt_coffee"],
        ["evt_walk"],
    ]


def test_timeline_rejects_unknown_or_duplicate_event_ids(client):
    missing = client.post("/api/v1/events/timeline", json={"event_ids": ["evt_missing"]})
    duplicate = client.post(
        "/api/v1/events/timeline",
        json={"event_ids": ["evt_same", "evt_same"]},
    )

    assert missing.status_code == 404
    assert missing.json()["code"] == "event_not_found"
    assert duplicate.status_code == 422
