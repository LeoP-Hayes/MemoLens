import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.db import Database
from app.domain import (
    DiaryConflictDraft,
    DiaryCreate,
    DiaryParagraphCreate,
    DiaryRecord,
    DiaryStyle,
    EventCreate,
    EventRecord,
    EventSequenceEdge,
    GenerationJobCreate,
    GenerationJobRecord,
    JobType,
)


def valid_event(asset_id: str) -> EventCreate:
    start = datetime(2026, 7, 11, 18, 0, tzinfo=UTC)
    return EventCreate(
        start_time=start,
        end_time=start + timedelta(minutes=20),
        source_ids=[asset_id],
        place_text="家中",
        people=[],
        activity="观察一盘橘子",
        visible_facts=["绿色盘子里放着多个橙色水果"],
        uncertain_claims=["无法确认水果的具体品种"],
        tags=["水果", "橘子"],
        confidence=0.92,
    )


def test_migrates_existing_week1_database_without_losing_assets(tmp_path):
    path = tmp_path / "legacy.db"
    connection = sqlite3.connect(path)
    connection.execute(
        """
        CREATE TABLE assets (
            id TEXT PRIMARY KEY, sha256 TEXT NOT NULL UNIQUE, original_name TEXT NOT NULL,
            media_type TEXT NOT NULL, original_path TEXT NOT NULL, processed_path TEXT NOT NULL,
            width INTEGER NOT NULL, height INTEGER NOT NULL, captured_at TEXT,
            size_bytes INTEGER NOT NULL, created_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        INSERT INTO assets VALUES (
            'asset_legacy', 'hash', 'legacy.jpg', 'image/jpeg', '/original.jpg',
            '/processed.jpg', 10, 10, NULL, 100, '2026-07-11T00:00:00+00:00'
        )
        """
    )
    connection.commit()
    connection.close()

    database = Database(path)
    database.initialize()
    database.initialize()

    with database.connect() as migrated:
        columns = {row["name"] for row in migrated.execute("PRAGMA table_info(assets)")}
        migration_count = migrated.execute(
            "SELECT COUNT(*) count FROM schema_migrations"
        ).fetchone()
        asset = migrated.execute("SELECT * FROM assets WHERE id = 'asset_legacy'").fetchone()
    assert {"processing_status", "failure_code"}.issubset(columns)
    assert migration_count["count"] == 6
    assert asset["original_name"] == "legacy.jpg"
    assert asset["processing_status"] == "processed"


def test_migrates_existing_diary_style_constraint_to_include_detailed(tmp_path):
    path = tmp_path / "legacy-diary-style.db"
    database = Database(path)
    database.initialize()

    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = OFF")
    connection.executescript(
        """
        CREATE TABLE diaries_legacy (
            id TEXT PRIMARY KEY,
            style TEXT NOT NULL CHECK (style IN ('natural', 'minimal', 'english')),
            title TEXT,
            body TEXT NOT NULL,
            user_input TEXT,
            prompt_version TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            conflicts_json TEXT NOT NULL DEFAULT '[]'
        );
        INSERT INTO diaries_legacy (
            id, style, title, body, user_input, prompt_version, provider, model,
            created_at, updated_at, conflicts_json
        ) VALUES (
            'diary_legacy', 'natural', NULL, '已有日记正文', NULL, 'diary_natural_v2',
            'mock', 'mock-model', '2026-07-16T00:00:00+00:00',
            '2026-07-16T00:00:00+00:00', '[]'
        );
        DROP TABLE diaries;
        ALTER TABLE diaries_legacy RENAME TO diaries;
        DELETE FROM schema_migrations WHERE version = 6;
        """
    )
    connection.commit()
    connection.close()

    database.initialize()

    with database.connect() as migrated:
        diary = migrated.execute("SELECT * FROM diaries WHERE id = 'diary_legacy'").fetchone()
        foreign_key_errors = migrated.execute("PRAGMA foreign_key_check").fetchall()
        paragraph_fk = migrated.execute("PRAGMA foreign_key_list(diary_paragraphs)").fetchall()
        migrated.execute(
            """
            INSERT INTO diaries (
                id, style, title, body, user_input, prompt_version, provider, model,
                created_at, updated_at, conflicts_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "diary_detailed",
                "detailed",
                None,
                "详细日记正文",
                None,
                "diary_detailed_v1",
                "mock",
                "mock-model",
                "2026-07-16T00:00:00+00:00",
                "2026-07-16T00:00:00+00:00",
                "[]",
            ),
        )

    assert diary["body"] == "已有日记正文"
    assert foreign_key_errors == []
    assert any(row[2] == "diaries" for row in paragraph_fk)


def test_event_round_trip_preserves_ordered_sources(client, upload_asset):
    database = client.app.state.database
    event = valid_event(upload_asset["id"])
    event_id = database.insert_event(event.model_dump(mode="json"))

    stored = EventRecord.model_validate(database.get_event(event_id))
    assert stored.id == event_id
    assert stored.source_ids == [upload_asset["id"]]
    assert stored.visible_facts == ["绿色盘子里放着多个橙色水果"]
    assert stored.confidence == pytest.approx(0.92)


def test_event_batch_insert_is_atomic(client, upload_asset):
    database = client.app.state.database
    first = valid_event(upload_asset["id"]).model_dump(mode="json")
    first["id"] = "evt_duplicate_batch"
    second = {**first, "activity": "第二条事件"}

    with pytest.raises(sqlite3.IntegrityError):
        database.insert_events([first, second])

    assert database.get_event("evt_duplicate_batch") is None


def test_corrupt_response_cache_is_removed_instead_of_reused(client):
    database = client.app.state.database
    with database.connect() as connection:
        connection.execute(
            "INSERT INTO response_cache VALUES (?, ?, ?)",
            ("broken", "not-json", "2026-07-16T00:00:00+00:00"),
        )

    assert database.get_cache("broken") is None
    with database.connect() as connection:
        remaining = connection.execute(
            "SELECT 1 FROM response_cache WHERE cache_key = ?", ("broken",)
        ).fetchone()
    assert remaining is None


def test_diary_conflict_draft_rejects_duplicate_event_refs():
    with pytest.raises(ValidationError, match="event_refs must not contain duplicates"):
        DiaryConflictDraft(
            user_claim="用户补充",
            event_refs=[1, 1],
            explanation="同一事件不应重复引用",
        )


def test_event_rejects_mixed_timezone_forms_as_validation_error():
    payload = valid_event("asset_1").model_dump(mode="json")
    payload["end_time"] = "2026-07-11T18:20:00"

    with pytest.raises(ValidationError, match="same timezone form"):
        EventCreate.model_validate(payload)


def test_event_round_trip_preserves_sequence_evidence(client, upload_asset):
    database = client.app.state.database
    second_asset = dict(database.get_asset(upload_asset["id"]))
    second_asset.update(
        {
            "id": "asset_sequence_after",
            "sha256": "sha-sequence-after",
            "original_name": "sequence-after.jpg",
        }
    )
    database.insert_asset(second_asset)
    event = valid_event(upload_asset["id"]).model_copy(
        update={
            "source_ids": [upload_asset["id"], second_asset["id"]],
            "sequence_edges": [
                EventSequenceEdge(
                    before_source_id=upload_asset["id"],
                    after_source_id=second_asset["id"],
                    basis="visual_state_transition",
                    evidence="前一画面和后一画面中同一杯子的液体状态发生变化",
                )
            ],
        }
    )
    event = EventCreate.model_validate(event.model_dump())

    event_id = database.insert_event(event.model_dump(mode="json"))
    stored = EventRecord.model_validate(database.get_event(event_id))

    assert len(stored.sequence_edges) == 1
    assert stored.sequence_edges[0].after_source_id == second_asset["id"]
    assert stored.sequence_edges[0].basis == "visual_state_transition"


def test_diary_round_trip_preserves_paragraph_evidence(client, upload_asset):
    database = client.app.state.database
    event_id = database.insert_event(valid_event(upload_asset["id"]).model_dump(mode="json"))
    diary = DiaryCreate(
        style=DiaryStyle.NATURAL,
        title="今天的水果",
        body="傍晚，我看到绿色盘子里放着一些橙色水果。",
        user_input="只写能确认的内容",
        prompt_version="diary_writing_v1",
        provider="mock",
        model="mock-test",
        paragraphs=[
            DiaryParagraphCreate(
                text="傍晚，我看到绿色盘子里放着一些橙色水果。",
                event_ids=[event_id],
                source_ids=[upload_asset["id"]],
            )
        ],
    )
    diary_id = database.insert_diary(diary.model_dump(mode="json"))

    stored = DiaryRecord.model_validate(database.get_diary(diary_id))
    assert stored.id == diary_id
    assert stored.style == DiaryStyle.NATURAL
    assert stored.paragraphs[0].event_ids == [event_id]
    assert stored.paragraphs[0].source_ids == [upload_asset["id"]]


@pytest.mark.parametrize(
    "changes",
    [
        {"source_ids": []},
        {"confidence": 1.1},
        {
            "start_time": datetime(2026, 7, 11, 19, tzinfo=UTC),
            "end_time": datetime(2026, 7, 11, 18, tzinfo=UTC),
        },
        {"visible_facts": ["  "]},
        {"activity": "  "},
        {"source_ids": ["asset_1", "asset_1"]},
        {
            "visible_facts": ["桌面上有水果"],
            "uncertain_claims": ["桌面上有水果"],
        },
        {
            "source_ids": ["asset_1", "asset_2"],
            "sequence_edges": [
                {
                    "before_source_id": "asset_1",
                    "after_source_id": "asset_missing",
                    "basis": "captured_at",
                    "evidence": "两个素材的 captured_at 不同",
                }
            ],
        },
        {
            "source_ids": ["asset_1", "asset_2"],
            "sequence_edges": [
                {
                    "before_source_id": "asset_1",
                    "after_source_id": "asset_2",
                    "basis": "visual_state_transition",
                    "evidence": "状态发生变化",
                },
                {
                    "before_source_id": "asset_2",
                    "after_source_id": "asset_1",
                    "basis": "visual_state_transition",
                    "evidence": "形成反向关系",
                },
            ],
        },
    ],
)
def test_event_rejects_invalid_domain_data(changes):
    data = valid_event("asset_1").model_dump()
    data.update(changes)
    with pytest.raises(ValidationError):
        EventCreate.model_validate(data)


def test_database_rejects_unknown_event_and_diary_references(client, upload_asset):
    database = client.app.state.database
    event_data = valid_event("asset_missing").model_dump(mode="json")
    with pytest.raises(ValueError, match="unknown assets"):
        database.insert_event(event_data)

    diary = DiaryCreate(
        style=DiaryStyle.MINIMAL,
        body="复盘",
        prompt_version="v1",
        provider="mock",
        model="mock",
        paragraphs=[
            DiaryParagraphCreate(
                text="复盘", event_ids=["event_missing"], source_ids=[upload_asset["id"]]
            )
        ],
    )
    with pytest.raises(ValueError, match="unknown events"):
        database.insert_diary(diary.model_dump(mode="json"))


def test_generation_job_starts_queued_and_is_idempotent(client):
    database = client.app.state.database
    job = GenerationJobCreate(
        job_type=JobType.EVENT_EXTRACTION,
        idempotency_key="event-extraction:asset-1",
    )
    job_id = database.create_generation_job(job.model_dump(mode="json"))
    stored = GenerationJobRecord.model_validate(database.get_generation_job(job_id))
    assert stored.status == "queued"

    database.update_generation_job(job_id, "running")
    database.update_generation_job(
        job_id,
        "succeeded",
        result_type="event",
        result_id="evt_result",
    )
    completed = GenerationJobRecord.model_validate(database.get_generation_job(job_id))
    assert completed.status == "succeeded"
    assert completed.started_at is not None
    assert completed.finished_at is not None
    assert completed.result_id == "evt_result"

    with pytest.raises(ValueError, match="invalid job transition"):
        database.update_generation_job(job_id, "running")

    with pytest.raises(sqlite3.IntegrityError):
        database.create_generation_job(job.model_dump(mode="json"))
