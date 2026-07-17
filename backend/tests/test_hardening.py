import sqlite3

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.db import Database


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider", "unknown"),
        ("max_upload_bytes", 0),
        ("max_image_pixels", 0),
        ("image_max_edge", 10),
        ("model_timeout_seconds", 0),
        ("model_max_output_tokens", 1),
        ("model_input_cost_per_million_usd", -1),
        ("app_timezone", "Mars/Olympus"),
        ("model_base_url", "file:///tmp/provider"),
        ("model_base_url", "https://secret@example.com/v1"),
        ("model_base_url", "https://example.com/v1?token=secret"),
        ("model_base_url", "https://example.com/v1#fragment"),
    ],
)
def test_settings_reject_unsafe_or_invalid_values(field, value):
    with pytest.raises(ValidationError):
        Settings(**{field: value})


def test_database_enables_concurrency_pragmas(tmp_path):
    database = Database(tmp_path / "db" / "memolens.db")
    database.initialize()

    with database.connect() as connection:
        assert connection.execute("PRAGMA busy_timeout").fetchone()[0] == 30_000
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1

    with sqlite3.connect(database.path) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
