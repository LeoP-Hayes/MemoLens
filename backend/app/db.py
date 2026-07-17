import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = NORMAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS assets (
                    id TEXT PRIMARY KEY,
                    sha256 TEXT NOT NULL UNIQUE,
                    original_name TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    original_path TEXT NOT NULL,
                    processed_path TEXT NOT NULL,
                    width INTEGER NOT NULL,
                    height INTEGER NOT NULL,
                    captured_at TEXT,
                    size_bytes INTEGER NOT NULL,
                    processing_status TEXT NOT NULL DEFAULT 'processed',
                    failure_code TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS response_cache (
                    cache_key TEXT PRIMARY KEY,
                    response_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS model_calls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    asset_count INTEGER NOT NULL,
                    input_tokens INTEGER,
                    output_tokens INTEGER,
                    latency_ms REAL NOT NULL,
                    cache_hit INTEGER NOT NULL,
                    estimated_cost_usd REAL,
                    status TEXT NOT NULL,
                    error_code TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )
            self._apply_migrations(connection)

    @staticmethod
    def _column_names(connection: sqlite3.Connection, table: str) -> set[str]:
        return {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}

    def _apply_migrations(self, connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        applied = {
            row["version"] for row in connection.execute("SELECT version FROM schema_migrations")
        }
        if 1 in applied:
            self._apply_day11_migration(connection, applied)
            self._apply_day12_migration(connection, applied)
            self._apply_day13_migration(connection, applied)
            self._apply_day14_migration(connection, applied)
            self._apply_day29_migration(connection, applied)
            return

        asset_columns = self._column_names(connection, "assets")
        if "processing_status" not in asset_columns:
            connection.execute(
                "ALTER TABLE assets ADD COLUMN processing_status TEXT NOT NULL DEFAULT 'processed'"
            )
        if "failure_code" not in asset_columns:
            connection.execute("ALTER TABLE assets ADD COLUMN failure_code TEXT")

        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                start_time TEXT,
                end_time TEXT,
                place_text TEXT,
                people_json TEXT NOT NULL,
                activity TEXT NOT NULL,
                visible_facts_json TEXT NOT NULL,
                uncertain_claims_json TEXT NOT NULL,
                sequence_edges_json TEXT NOT NULL DEFAULT '[]',
                tags_json TEXT NOT NULL,
                confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS event_assets (
                event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                asset_id TEXT NOT NULL REFERENCES assets(id) ON DELETE RESTRICT,
                position INTEGER NOT NULL,
                PRIMARY KEY (event_id, asset_id),
                UNIQUE (event_id, position)
            );
            CREATE INDEX IF NOT EXISTS idx_events_start_time ON events(start_time);
            CREATE INDEX IF NOT EXISTS idx_event_assets_asset_id ON event_assets(asset_id);

            CREATE TABLE IF NOT EXISTS diaries (
                id TEXT PRIMARY KEY,
                style TEXT NOT NULL CHECK (style IN ('natural', 'detailed', 'minimal', 'english')),
                title TEXT,
                body TEXT NOT NULL,
                user_input TEXT,
                prompt_version TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS diary_paragraphs (
                id TEXT PRIMARY KEY,
                diary_id TEXT NOT NULL REFERENCES diaries(id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                text TEXT NOT NULL,
                UNIQUE (diary_id, position)
            );
            CREATE TABLE IF NOT EXISTS diary_paragraph_events (
                paragraph_id TEXT NOT NULL REFERENCES diary_paragraphs(id) ON DELETE CASCADE,
                event_id TEXT NOT NULL REFERENCES events(id) ON DELETE RESTRICT,
                position INTEGER NOT NULL,
                PRIMARY KEY (paragraph_id, event_id),
                UNIQUE (paragraph_id, position)
            );
            CREATE TABLE IF NOT EXISTS diary_paragraph_assets (
                paragraph_id TEXT NOT NULL REFERENCES diary_paragraphs(id) ON DELETE CASCADE,
                asset_id TEXT NOT NULL REFERENCES assets(id) ON DELETE RESTRICT,
                position INTEGER NOT NULL,
                PRIMARY KEY (paragraph_id, asset_id),
                UNIQUE (paragraph_id, position)
            );

            CREATE TABLE IF NOT EXISTS generation_jobs (
                id TEXT PRIMARY KEY,
                job_type TEXT NOT NULL CHECK (
                    job_type IN ('event_extraction', 'diary_generation', 'memory_index')
                ),
                status TEXT NOT NULL CHECK (
                    status IN ('queued', 'running', 'succeeded', 'failed')
                ),
                idempotency_key TEXT NOT NULL UNIQUE,
                result_type TEXT,
                result_id TEXT,
                error_code TEXT,
                created_at TEXT NOT NULL,
                started_at TEXT,
                finished_at TEXT,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_generation_jobs_status
            ON generation_jobs(status, created_at);
            """
        )
        connection.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
            (1, "day8_domain_models", utc_now()),
        )
        self._apply_day11_migration(connection, applied)
        self._apply_day12_migration(connection, applied)
        self._apply_day13_migration(connection, applied)
        self._apply_day14_migration(connection, applied)
        self._apply_day29_migration(connection, applied)

    def _apply_day11_migration(self, connection: sqlite3.Connection, applied: set[int]) -> None:
        if 2 in applied:
            return
        diary_columns = self._column_names(connection, "diaries")
        if "conflicts_json" not in diary_columns:
            connection.execute(
                "ALTER TABLE diaries ADD COLUMN conflicts_json TEXT NOT NULL DEFAULT '[]'"
            )
        connection.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
            (2, "day11_diary_conflicts", utc_now()),
        )

    def _apply_day12_migration(self, connection: sqlite3.Connection, applied: set[int]) -> None:
        if 3 in applied:
            return
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS memory_documents (
                event_id TEXT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
                searchable_text TEXT NOT NULL,
                fts_text TEXT NOT NULL,
                embedding_json TEXT NOT NULL,
                embedding_model TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                start_time TEXT,
                end_time TEXT,
                tags_json TEXT NOT NULL,
                source_ids_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_memory_documents_start_time
            ON memory_documents(start_time);
            CREATE INDEX IF NOT EXISTS idx_memory_documents_content_hash
            ON memory_documents(content_hash);
            CREATE VIRTUAL TABLE IF NOT EXISTS memory_documents_fts USING fts5(
                event_id UNINDEXED,
                fts_text,
                tokenize = 'unicode61 remove_diacritics 2'
            );
            """
        )
        connection.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
            (3, "day12_memory_search", utc_now()),
        )

    def _apply_day13_migration(self, connection: sqlite3.Connection, applied: set[int]) -> None:
        if 4 in applied:
            return
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS memory_answer_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                retrieval_query TEXT NOT NULL,
                parsed_filters_json TEXT NOT NULL,
                candidate_event_ids_json TEXT NOT NULL,
                cited_event_ids_json TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('answered', 'refused', 'failed')),
                latency_ms REAL NOT NULL,
                error_code TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_memory_answer_runs_created_at
            ON memory_answer_runs(created_at);
            """
        )
        connection.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
            (4, "day13_memory_answer_audit", utc_now()),
        )

    def _apply_day14_migration(self, connection: sqlite3.Connection, applied: set[int]) -> None:
        if 5 in applied:
            return
        event_columns = self._column_names(connection, "events")
        if "sequence_edges_json" not in event_columns:
            connection.execute(
                "ALTER TABLE events ADD COLUMN sequence_edges_json TEXT NOT NULL DEFAULT '[]'"
            )
        connection.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
            (5, "day14_event_sequence_evidence", utc_now()),
        )

    def _apply_day29_migration(self, connection: sqlite3.Connection, applied: set[int]) -> None:
        if 6 in applied:
            return
        diary_sql_row = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'diaries'"
        ).fetchone()
        diary_sql = (diary_sql_row["sql"] if diary_sql_row else "") or ""
        if "'detailed'" not in diary_sql:
            connection.execute("PRAGMA foreign_keys = OFF")
            try:
                connection.executescript(
                    """
                    CREATE TABLE diaries_new (
                        id TEXT PRIMARY KEY,
                        style TEXT NOT NULL CHECK (
                            style IN ('natural', 'detailed', 'minimal', 'english')
                        ),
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
                    INSERT INTO diaries_new (
                        id, style, title, body, user_input, prompt_version, provider, model,
                        created_at, updated_at, conflicts_json
                    )
                    SELECT id, style, title, body, user_input, prompt_version, provider, model,
                           created_at, updated_at, conflicts_json
                    FROM diaries;
                    DROP TABLE diaries;
                    ALTER TABLE diaries_new RENAME TO diaries;
                    """
                )
            finally:
                connection.execute("PRAGMA foreign_keys = ON")
            foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
            if foreign_key_errors:
                raise RuntimeError("day29 diary style migration introduced foreign key errors")
        connection.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
            (6, "day29_detailed_diary_style", utc_now()),
        )

    def get_asset(self, asset_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
            return dict(row) if row else None

    def get_asset_by_hash(self, sha256: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM assets WHERE sha256 = ?", (sha256,)).fetchone()
            return dict(row) if row else None

    def insert_asset(self, asset: dict[str, Any]) -> None:
        fields = ", ".join(asset)
        placeholders = ", ".join("?" for _ in asset)
        with self.connect() as connection:
            connection.execute(
                f"INSERT INTO assets ({fields}) VALUES ({placeholders})", tuple(asset.values())
            )

    def insert_asset_or_get_existing(self, asset: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Insert an Asset or return the row that won a concurrent hash race."""
        fields = ", ".join(asset)
        placeholders = ", ".join("?" for _ in asset)
        with self.connect() as connection:
            try:
                connection.execute(
                    f"INSERT INTO assets ({fields}) VALUES ({placeholders})",
                    tuple(asset.values()),
                )
            except sqlite3.IntegrityError:
                existing = connection.execute(
                    "SELECT * FROM assets WHERE sha256 = ?", (asset["sha256"],)
                ).fetchone()
                if existing is None:
                    raise
                return dict(existing), True
        return asset, False

    def get_cache(self, cache_key: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT response_json FROM response_cache WHERE cache_key = ?", (cache_key,)
            ).fetchone()
            if row is None:
                return None
            try:
                cached = json.loads(row["response_json"])
            except (json.JSONDecodeError, TypeError):
                cached = None
            if not isinstance(cached, dict):
                connection.execute("DELETE FROM response_cache WHERE cache_key = ?", (cache_key,))
                return None
            return cached

    def put_cache(self, cache_key: str, response: dict[str, Any]) -> None:
        with self.connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO response_cache VALUES (?, ?, ?)",
                (cache_key, json.dumps(response, ensure_ascii=False), utc_now()),
            )

    def record_call(self, record: dict[str, Any]) -> None:
        fields = ", ".join(record)
        placeholders = ", ".join("?" for _ in record)
        with self.connect() as connection:
            connection.execute(
                f"INSERT INTO model_calls ({fields}) VALUES ({placeholders})",
                tuple(record.values()),
            )

    def usage_summary(self) -> dict[str, Any]:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) call_count,
                       COALESCE(SUM(cache_hit), 0) cache_hits,
                       COALESCE(AVG(latency_ms), 0) average_latency_ms,
                       COALESCE(SUM(input_tokens), 0) input_tokens,
                       COALESCE(SUM(output_tokens), 0) output_tokens,
                       COALESCE(SUM(estimated_cost_usd), 0) estimated_cost_usd
                FROM model_calls
                """
            ).fetchone()
            return dict(row)

    @staticmethod
    def _existing_ids(connection: sqlite3.Connection, table: str, ids: list[str]) -> set[str]:
        if not ids:
            return set()
        placeholders = ", ".join("?" for _ in ids)
        rows = connection.execute(
            f"SELECT id FROM {table} WHERE id IN ({placeholders})", ids
        ).fetchall()
        return {row["id"] for row in rows}

    @staticmethod
    def _insert_event(connection: sqlite3.Connection, event: dict[str, Any]) -> str:
        event_id = event.get("id") or f"evt_{uuid4().hex}"
        source_ids = list(event["source_ids"])
        now = utc_now()
        connection.execute(
            """
            INSERT INTO events (
                id, start_time, end_time, place_text, people_json, activity,
                visible_facts_json, uncertain_claims_json, sequence_edges_json,
                tags_json, confidence, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                event.get("start_time"),
                event.get("end_time"),
                event.get("place_text"),
                json.dumps(event.get("people", []), ensure_ascii=False),
                event["activity"],
                json.dumps(event["visible_facts"], ensure_ascii=False),
                json.dumps(event.get("uncertain_claims", []), ensure_ascii=False),
                json.dumps(event.get("sequence_edges", []), ensure_ascii=False),
                json.dumps(event.get("tags", []), ensure_ascii=False),
                event["confidence"],
                now,
                now,
            ),
        )
        connection.executemany(
            "INSERT INTO event_assets (event_id, asset_id, position) VALUES (?, ?, ?)",
            [(event_id, asset_id, position) for position, asset_id in enumerate(source_ids)],
        )
        return event_id

    def insert_events(self, events: list[dict[str, Any]]) -> list[str]:
        if not events:
            return []
        source_ids = list(
            dict.fromkeys(source_id for event in events for source_id in event["source_ids"])
        )
        with self.connect() as connection:
            missing = set(source_ids) - self._existing_ids(connection, "assets", source_ids)
            if missing:
                raise ValueError(f"event references unknown assets: {sorted(missing)}")
            return [self._insert_event(connection, event) for event in events]

    def insert_event(self, event: dict[str, Any]) -> str:
        return self.insert_events([event])[0]

    def get_event(self, event_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if not row:
                return None
            source_ids = [
                item["asset_id"]
                for item in connection.execute(
                    """
                    SELECT asset_id FROM event_assets
                    WHERE event_id = ? ORDER BY position
                    """,
                    (event_id,),
                )
            ]
        event = dict(row)
        event["source_ids"] = source_ids
        for stored, public in (
            ("people_json", "people"),
            ("visible_facts_json", "visible_facts"),
            ("uncertain_claims_json", "uncertain_claims"),
            ("sequence_edges_json", "sequence_edges"),
            ("tags_json", "tags"),
        ):
            event[public] = json.loads(event.pop(stored))
        return event

    def list_events(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            event_ids = [
                row["id"]
                for row in connection.execute("SELECT id FROM events ORDER BY created_at, id")
            ]
        return [event for event_id in event_ids if (event := self.get_event(event_id))]

    def update_event(self, event_id: str, event: dict[str, Any]) -> None:
        source_ids = list(event["source_ids"])
        with self.connect() as connection:
            if not connection.execute("SELECT 1 FROM events WHERE id = ?", (event_id,)).fetchone():
                raise ValueError(f"event not found: {event_id}")
            missing = set(source_ids) - self._existing_ids(connection, "assets", source_ids)
            if missing:
                raise ValueError(f"event references unknown assets: {sorted(missing)}")
            connection.execute(
                """
                UPDATE events
                SET start_time = ?, end_time = ?, place_text = ?, people_json = ?,
                    activity = ?, visible_facts_json = ?, uncertain_claims_json = ?,
                    sequence_edges_json = ?, tags_json = ?, confidence = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    event.get("start_time"),
                    event.get("end_time"),
                    event.get("place_text"),
                    json.dumps(event.get("people", []), ensure_ascii=False),
                    event["activity"],
                    json.dumps(event["visible_facts"], ensure_ascii=False),
                    json.dumps(event.get("uncertain_claims", []), ensure_ascii=False),
                    json.dumps(event.get("sequence_edges", []), ensure_ascii=False),
                    json.dumps(event.get("tags", []), ensure_ascii=False),
                    event["confidence"],
                    utc_now(),
                    event_id,
                ),
            )
            connection.execute("DELETE FROM event_assets WHERE event_id = ?", (event_id,))
            connection.executemany(
                "INSERT INTO event_assets (event_id, asset_id, position) VALUES (?, ?, ?)",
                [(event_id, asset_id, position) for position, asset_id in enumerate(source_ids)],
            )

    def delete_event(self, event_id: str) -> None:
        with self.connect() as connection:
            connection.execute("DELETE FROM events WHERE id = ?", (event_id,))

    def get_event_diary_snippets(self, event_id: str) -> list[str]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT paragraph.text
                FROM diary_paragraphs paragraph
                JOIN diary_paragraph_events relation
                  ON relation.paragraph_id = paragraph.id
                JOIN diaries diary ON diary.id = paragraph.diary_id
                WHERE relation.event_id = ?
                ORDER BY diary.created_at, paragraph.position, paragraph.id
                """,
                (event_id,),
            ).fetchall()
        return list(dict.fromkeys(row["text"] for row in rows))

    def get_event_diary_evidence(self, event_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT diary.id diary_id, paragraph.id paragraph_id, paragraph.text
                FROM diary_paragraphs paragraph
                JOIN diary_paragraph_events relation
                  ON relation.paragraph_id = paragraph.id
                JOIN diaries diary ON diary.id = paragraph.diary_id
                WHERE relation.event_id = ?
                ORDER BY diary.created_at, paragraph.position, paragraph.id
                """,
                (event_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def upsert_memory_document(self, document: dict[str, Any]) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO memory_documents (
                    event_id, searchable_text, fts_text, embedding_json, embedding_model,
                    content_hash, start_time, end_time, tags_json, source_ids_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(event_id) DO UPDATE SET
                    searchable_text = excluded.searchable_text,
                    fts_text = excluded.fts_text,
                    embedding_json = excluded.embedding_json,
                    embedding_model = excluded.embedding_model,
                    content_hash = excluded.content_hash,
                    start_time = excluded.start_time,
                    end_time = excluded.end_time,
                    tags_json = excluded.tags_json,
                    source_ids_json = excluded.source_ids_json,
                    updated_at = excluded.updated_at
                """,
                (
                    document["event_id"],
                    document["searchable_text"],
                    document["fts_text"],
                    json.dumps(document["embedding"]),
                    document["embedding_model"],
                    document["content_hash"],
                    document.get("start_time"),
                    document.get("end_time"),
                    json.dumps(document.get("tags", []), ensure_ascii=False),
                    json.dumps(document.get("source_ids", []), ensure_ascii=False),
                    utc_now(),
                ),
            )
            connection.execute(
                "DELETE FROM memory_documents_fts WHERE event_id = ?",
                (document["event_id"],),
            )
            connection.execute(
                "INSERT INTO memory_documents_fts (event_id, fts_text) VALUES (?, ?)",
                (document["event_id"], document["fts_text"]),
            )

    def list_memory_documents(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute("SELECT * FROM memory_documents ORDER BY event_id").fetchall()
        documents = [dict(row) for row in rows]
        for document in documents:
            document["embedding"] = json.loads(document.pop("embedding_json"))
            document["tags"] = json.loads(document.pop("tags_json"))
            document["source_ids"] = json.loads(document.pop("source_ids_json"))
        return documents

    def delete_memory_documents_not_in(self, event_ids: set[str]) -> int:
        with self.connect() as connection:
            orphaned_fts = {
                row["event_id"]
                for row in connection.execute(
                    """
                    SELECT event_id FROM memory_documents_fts
                    WHERE event_id NOT IN (SELECT event_id FROM memory_documents)
                    """
                )
            }
            if orphaned_fts:
                orphan_placeholders = ", ".join("?" for _ in orphaned_fts)
                connection.execute(
                    f"DELETE FROM memory_documents_fts WHERE event_id IN ({orphan_placeholders})",
                    sorted(orphaned_fts),
                )
            existing = {
                row["event_id"]
                for row in connection.execute("SELECT event_id FROM memory_documents")
            }
            stale = sorted(existing - event_ids)
            if not stale:
                return len(orphaned_fts)
            placeholders = ", ".join("?" for _ in stale)
            connection.execute(
                f"DELETE FROM memory_documents_fts WHERE event_id IN ({placeholders})",
                stale,
            )
            connection.execute(
                f"DELETE FROM memory_documents WHERE event_id IN ({placeholders})",
                stale,
            )
            return len(set(stale) | orphaned_fts)

    def clear_memory_documents(self) -> None:
        with self.connect() as connection:
            connection.execute("DELETE FROM memory_documents_fts")
            connection.execute("DELETE FROM memory_documents")

    def keyword_search(self, fts_query: str, limit: int) -> list[str]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT event_id
                FROM memory_documents_fts
                WHERE memory_documents_fts MATCH ?
                ORDER BY bm25(memory_documents_fts), event_id
                LIMIT ?
                """,
                (fts_query, limit),
            ).fetchall()
        return [row["event_id"] for row in rows]

    def record_memory_answer(self, record: dict[str, Any]) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO memory_answer_runs (
                    question, retrieval_query, parsed_filters_json,
                    candidate_event_ids_json, cited_event_ids_json,
                    status, latency_ms, error_code, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["question"],
                    record["retrieval_query"],
                    json.dumps(record.get("parsed_filters", {}), ensure_ascii=False),
                    json.dumps(record.get("candidate_event_ids", []), ensure_ascii=False),
                    json.dumps(record.get("cited_event_ids", []), ensure_ascii=False),
                    record["status"],
                    record["latency_ms"],
                    record.get("error_code"),
                    utc_now(),
                ),
            )

    def list_memory_answer_runs(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute("SELECT * FROM memory_answer_runs ORDER BY id").fetchall()
        records = [dict(row) for row in rows]
        for record in records:
            record["parsed_filters"] = json.loads(record.pop("parsed_filters_json"))
            record["candidate_event_ids"] = json.loads(record.pop("candidate_event_ids_json"))
            record["cited_event_ids"] = json.loads(record.pop("cited_event_ids_json"))
        return records

    def insert_diary(self, diary: dict[str, Any]) -> str:
        diary_id = diary.get("id") or f"diary_{uuid4().hex}"
        paragraphs = list(diary["paragraphs"])
        event_ids = [event_id for paragraph in paragraphs for event_id in paragraph["event_ids"]]
        source_ids = [
            source_id for paragraph in paragraphs for source_id in paragraph["source_ids"]
        ]
        now = utc_now()
        with self.connect() as connection:
            missing_events = set(event_ids) - self._existing_ids(connection, "events", event_ids)
            missing_assets = set(source_ids) - self._existing_ids(connection, "assets", source_ids)
            if missing_events:
                raise ValueError(f"diary references unknown events: {sorted(missing_events)}")
            if missing_assets:
                raise ValueError(f"diary references unknown assets: {sorted(missing_assets)}")
            connection.execute(
                """
                INSERT INTO diaries (
                    id, style, title, body, user_input, prompt_version, provider, model,
                    conflicts_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    diary_id,
                    diary["style"],
                    diary.get("title"),
                    diary["body"],
                    diary.get("user_input"),
                    diary["prompt_version"],
                    diary["provider"],
                    diary["model"],
                    json.dumps(diary.get("conflicts", []), ensure_ascii=False),
                    now,
                    now,
                ),
            )
            for position, paragraph in enumerate(paragraphs):
                paragraph_id = f"paragraph_{uuid4().hex}"
                connection.execute(
                    """
                    INSERT INTO diary_paragraphs (id, diary_id, position, text)
                    VALUES (?, ?, ?, ?)
                    """,
                    (paragraph_id, diary_id, position, paragraph["text"]),
                )
                connection.executemany(
                    """
                    INSERT INTO diary_paragraph_events (paragraph_id, event_id, position)
                    VALUES (?, ?, ?)
                    """,
                    [
                        (paragraph_id, event_id, event_position)
                        for event_position, event_id in enumerate(paragraph["event_ids"])
                    ],
                )
                connection.executemany(
                    """
                    INSERT INTO diary_paragraph_assets (paragraph_id, asset_id, position)
                    VALUES (?, ?, ?)
                    """,
                    [
                        (paragraph_id, asset_id, asset_position)
                        for asset_position, asset_id in enumerate(paragraph["source_ids"])
                    ],
                )
        return diary_id

    def get_diary(self, diary_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM diaries WHERE id = ?", (diary_id,)).fetchone()
            if not row:
                return None
            paragraph_rows = connection.execute(
                """
                SELECT * FROM diary_paragraphs
                WHERE diary_id = ? ORDER BY position
                """,
                (diary_id,),
            ).fetchall()
            paragraphs = []
            for paragraph in paragraph_rows:
                event_ids = [
                    item["event_id"]
                    for item in connection.execute(
                        """
                        SELECT event_id FROM diary_paragraph_events
                        WHERE paragraph_id = ? ORDER BY position
                        """,
                        (paragraph["id"],),
                    )
                ]
                source_ids = [
                    item["asset_id"]
                    for item in connection.execute(
                        """
                        SELECT asset_id FROM diary_paragraph_assets
                        WHERE paragraph_id = ? ORDER BY position
                        """,
                        (paragraph["id"],),
                    )
                ]
                paragraphs.append(
                    {
                        "id": paragraph["id"],
                        "position": paragraph["position"],
                        "text": paragraph["text"],
                        "event_ids": event_ids,
                        "source_ids": source_ids,
                    }
                )
        diary = dict(row)
        diary["paragraphs"] = paragraphs
        diary["conflicts"] = json.loads(diary.pop("conflicts_json"))
        return diary

    def update_diary(self, diary_id: str, diary: dict[str, Any]) -> None:
        paragraphs = list(diary["paragraphs"])
        event_ids = [event_id for paragraph in paragraphs for event_id in paragraph["event_ids"]]
        source_ids = [
            source_id for paragraph in paragraphs for source_id in paragraph["source_ids"]
        ]
        now = utc_now()
        with self.connect() as connection:
            if not connection.execute("SELECT 1 FROM diaries WHERE id = ?", (diary_id,)).fetchone():
                raise ValueError(f"diary not found: {diary_id}")
            missing_events = set(event_ids) - self._existing_ids(connection, "events", event_ids)
            missing_assets = set(source_ids) - self._existing_ids(connection, "assets", source_ids)
            if missing_events:
                raise ValueError(f"diary references unknown events: {sorted(missing_events)}")
            if missing_assets:
                raise ValueError(f"diary references unknown assets: {sorted(missing_assets)}")
            connection.execute(
                """
                UPDATE diaries
                SET title = ?, body = ?, user_input = ?, conflicts_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    diary.get("title"),
                    diary["body"],
                    diary.get("user_input"),
                    json.dumps(diary.get("conflicts", []), ensure_ascii=False),
                    now,
                    diary_id,
                ),
            )
            connection.execute("DELETE FROM diary_paragraphs WHERE diary_id = ?", (diary_id,))
            for position, paragraph in enumerate(paragraphs):
                paragraph_id = f"paragraph_{uuid4().hex}"
                connection.execute(
                    """
                    INSERT INTO diary_paragraphs (id, diary_id, position, text)
                    VALUES (?, ?, ?, ?)
                    """,
                    (paragraph_id, diary_id, position, paragraph["text"]),
                )
                connection.executemany(
                    """
                    INSERT INTO diary_paragraph_events (paragraph_id, event_id, position)
                    VALUES (?, ?, ?)
                    """,
                    [
                        (paragraph_id, event_id, event_position)
                        for event_position, event_id in enumerate(paragraph["event_ids"])
                    ],
                )
                connection.executemany(
                    """
                    INSERT INTO diary_paragraph_assets (paragraph_id, asset_id, position)
                    VALUES (?, ?, ?)
                    """,
                    [
                        (paragraph_id, asset_id, asset_position)
                        for asset_position, asset_id in enumerate(paragraph["source_ids"])
                    ],
                )

    def create_generation_job(self, job: dict[str, Any]) -> str:
        job_id = job.get("id") or f"job_{uuid4().hex}"
        now = utc_now()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO generation_jobs (
                    id, job_type, status, idempotency_key, created_at, updated_at
                ) VALUES (?, ?, 'queued', ?, ?, ?)
                """,
                (job_id, job["job_type"], job["idempotency_key"], now, now),
            )
        return job_id

    def get_generation_job(self, job_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM generation_jobs WHERE id = ?", (job_id,)
            ).fetchone()
            return dict(row) if row else None

    def update_generation_job(
        self,
        job_id: str,
        status: str,
        *,
        result_type: str | None = None,
        result_id: str | None = None,
        error_code: str | None = None,
    ) -> None:
        allowed = {
            "queued": {"running", "failed"},
            "running": {"succeeded", "failed"},
            "succeeded": set(),
            "failed": set(),
        }
        with self.connect() as connection:
            current = connection.execute(
                "SELECT status FROM generation_jobs WHERE id = ?", (job_id,)
            ).fetchone()
            if not current:
                raise ValueError(f"generation job not found: {job_id}")
            if status not in allowed[current["status"]]:
                raise ValueError(f"invalid job transition: {current['status']} -> {status}")
            now = utc_now()
            started_at = now if status == "running" else None
            finished_at = now if status in {"succeeded", "failed"} else None
            connection.execute(
                """
                UPDATE generation_jobs
                SET status = ?,
                    result_type = COALESCE(?, result_type),
                    result_id = COALESCE(?, result_id),
                    error_code = COALESCE(?, error_code),
                    started_at = COALESCE(?, started_at),
                    finished_at = COALESCE(?, finished_at),
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    result_type,
                    result_id,
                    error_code,
                    started_at,
                    finished_at,
                    now,
                    job_id,
                ),
            )
