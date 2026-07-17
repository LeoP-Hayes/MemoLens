import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data",
        database_path=tmp_path / "test.db",
        provider="mock",
        model_id="mock-test",
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def jpeg_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1600, 900), color=(20, 100, 180)).save(buffer, "JPEG")
    return buffer.getvalue()


@pytest.fixture
def upload_asset(client, jpeg_bytes):
    response = client.post("/api/v1/assets", files={"file": ("test.jpg", jpeg_bytes, "image/jpeg")})
    assert response.status_code == 201
    return response.json()
