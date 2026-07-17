from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="MEMOLENS_", extra="ignore", case_sensitive=False
    )

    app_name: str = "MemoLens API"
    environment: str = "development"
    data_dir: Path = Path("data")
    database_path: Path | None = None
    max_upload_bytes: int = Field(default=20 * 1024 * 1024, ge=1, le=100 * 1024 * 1024)
    max_image_pixels: int = Field(default=40_000_000, ge=1, le=200_000_000)
    image_max_edge: int = Field(default=1280, ge=64, le=8192)
    provider: Literal["mock", "openai_compatible", "minicpm_v"] = "mock"
    model_id: str = "mock-minicpm-v"
    model_base_url: str = "http://127.0.0.1:8001/v1"
    model_api_key: str = Field(default="", repr=False)
    model_timeout_seconds: float = Field(default=90.0, gt=0, le=600)
    model_max_output_tokens: int = Field(default=800, ge=64, le=32768)
    model_input_cost_per_million_usd: float = Field(default=0.0, ge=0)
    model_output_cost_per_million_usd: float = Field(default=0.0, ge=0)
    prompt_version: str = "visual_qa_v4"
    event_extraction_prompt_version: str = "event_extraction_v7"
    search_embedding_dimensions: int = Field(default=256, ge=32, le=4096)
    search_vector_backend: Literal["auto", "faiss", "python", "disabled"] = "auto"
    search_rrf_k: int = Field(default=60, ge=1, le=1000)
    app_timezone: str = "Asia/Shanghai"

    @field_validator("model_id", "prompt_version", "event_extraction_prompt_version")
    @classmethod
    def require_non_empty_identifier(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be empty")
        return value

    @field_validator("model_base_url")
    @classmethod
    def validate_model_base_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("must be an absolute HTTP(S) URL")
        if parsed.username or parsed.password:
            raise ValueError("must not contain embedded credentials")
        if parsed.query or parsed.fragment:
            raise ValueError("must not contain a query string or fragment")
        return value

    @field_validator("app_timezone")
    @classmethod
    def validate_app_timezone(cls, value: str) -> str:
        value = value.strip()
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("must be a valid IANA timezone") from exc
        return value

    @property
    def resolved_database_path(self) -> Path:
        return self.database_path or self.data_dir / "memolens.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
