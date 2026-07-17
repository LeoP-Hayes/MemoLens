import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, File, Request, UploadFile, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.db import Database
from app.domain import DiaryRecord, EventRecord
from app.errors import AppError, map_provider_error
from app.providers import create_provider
from app.schemas import (
    AssetResponse,
    DiaryEditRequest,
    DiaryGenerateRequest,
    DiaryGenerationResponse,
    DiaryRewriteRequest,
    ErrorResponse,
    EventExtractionRequest,
    EventExtractionResponse,
    EventTimelineRequest,
    EventTimelineResponse,
    HealthResponse,
    MemoryAnswerRequest,
    MemoryAnswerResponse,
    MemoryIndexResponse,
    MemorySearchRequest,
    MemorySearchResponse,
    ProviderInfo,
    ProviderTestResponse,
    QARequest,
    QAResponse,
)
from app.services.diaries import DiaryService
from app.services.events import EventExtractionService
from app.services.media import save_image
from app.services.memory import MemorySearchService
from app.services.memory_answer import MemoryAnswerService
from app.services.qa import QAService
from app.services.timeline import EventTimelineService

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    database = Database(app_settings.resolved_database_path)
    provider = create_provider(app_settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        app_settings.data_dir.mkdir(parents=True, exist_ok=True)
        database.initialize()
        yield

    app = FastAPI(title=app_settings.app_name, version="0.1.0", lifespan=lifespan)
    app.state.settings = app_settings
    app.state.database = database
    app.state.provider = provider

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        body = ErrorResponse(
            code=exc.code, message=exc.message, retryable=exc.retryable
        ).model_dump()
        return JSONResponse(status_code=exc.status_code, content=body)

    @app.exception_handler(RequestValidationError)
    async def request_validation_error_handler(
        _: Request, __: RequestValidationError
    ) -> JSONResponse:
        body = ErrorResponse(
            code="invalid_request",
            message="请求参数格式或取值无效",
            retryable=False,
        ).model_dump()
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content=body)

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled_request_error method=%s path=%s",
            request.method,
            request.url.path,
        )
        body = ErrorResponse(
            code="internal_error",
            message="服务内部错误，请稍后重试",
            retryable=True,
        ).model_dump()
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=body)

    def get_database() -> Database:
        return app.state.database

    @app.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", environment=app_settings.environment)

    @app.post("/api/v1/assets", response_model=AssetResponse, status_code=status.HTTP_201_CREATED)
    async def upload_asset(
        file: Annotated[UploadFile, File()], db: Annotated[Database, Depends(get_database)]
    ) -> AssetResponse:
        asset, deduplicated = await save_image(file, app_settings, db)
        return AssetResponse(**asset, deduplicated=deduplicated)

    @app.get("/api/v1/assets/{asset_id}", response_model=AssetResponse)
    async def get_asset(
        asset_id: str, db: Annotated[Database, Depends(get_database)]
    ) -> AssetResponse:
        asset = db.get_asset(asset_id)
        if not asset:
            raise AppError(status.HTTP_404_NOT_FOUND, "asset_not_found", "素材不存在", False)
        return AssetResponse(**asset)

    @app.post("/api/v1/qa", response_model=QAResponse)
    async def visual_qa(
        request: QARequest, db: Annotated[Database, Depends(get_database)]
    ) -> QAResponse:
        return await QAService(db, app.state.provider, app_settings).answer(request)

    @app.post("/api/v1/events/extract", response_model=EventExtractionResponse)
    async def extract_events(
        request: EventExtractionRequest,
        db: Annotated[Database, Depends(get_database)],
    ) -> EventExtractionResponse:
        return await EventExtractionService(db, app.state.provider, app_settings).extract(request)

    @app.post("/api/v1/events/timeline", response_model=EventTimelineResponse)
    async def build_event_timeline(
        request: EventTimelineRequest,
        db: Annotated[Database, Depends(get_database)],
    ) -> EventTimelineResponse:
        return EventTimelineService(db).build(request)

    @app.post("/api/v1/diaries/generate", response_model=DiaryGenerationResponse)
    async def generate_diary(
        request: DiaryGenerateRequest,
        db: Annotated[Database, Depends(get_database)],
    ) -> DiaryGenerationResponse:
        return await DiaryService(db, app.state.provider, app_settings).generate(request)

    @app.get("/api/v1/diaries/{diary_id}", response_model=DiaryRecord)
    async def get_diary(
        diary_id: str,
        db: Annotated[Database, Depends(get_database)],
    ) -> DiaryRecord:
        return DiaryService(db, app.state.provider, app_settings).get(diary_id)

    @app.patch("/api/v1/diaries/{diary_id}", response_model=DiaryRecord)
    async def edit_diary(
        diary_id: str,
        request: DiaryEditRequest,
        db: Annotated[Database, Depends(get_database)],
    ) -> DiaryRecord:
        return DiaryService(db, app.state.provider, app_settings).edit(diary_id, request)

    @app.post(
        "/api/v1/diaries/{diary_id}/rewrite",
        response_model=DiaryGenerationResponse,
    )
    async def rewrite_diary(
        diary_id: str,
        request: DiaryRewriteRequest,
        db: Annotated[Database, Depends(get_database)],
    ) -> DiaryGenerationResponse:
        return await DiaryService(db, app.state.provider, app_settings).rewrite(diary_id, request)

    @app.post("/api/v1/memory/index/rebuild", response_model=MemoryIndexResponse)
    async def rebuild_memory_index(
        db: Annotated[Database, Depends(get_database)],
    ) -> MemoryIndexResponse:
        return MemorySearchService(db, app_settings).rebuild()

    @app.get("/api/v1/memory/events", response_model=list[EventRecord])
    async def browse_memory_events(
        db: Annotated[Database, Depends(get_database)],
    ) -> list[EventRecord]:
        """Return the latest persisted events for the minimal memory browser."""
        events = [EventRecord.model_validate(event) for event in db.list_events()]
        return sorted(
            events,
            key=lambda event: (event.start_time or event.created_at, event.id),
            reverse=True,
        )[:100]

    @app.post("/api/v1/memory/search", response_model=MemorySearchResponse)
    async def search_memory(
        request: MemorySearchRequest,
        db: Annotated[Database, Depends(get_database)],
    ) -> MemorySearchResponse:
        return MemorySearchService(db, app_settings).search(request)

    @app.post("/api/v1/memory/answer", response_model=MemoryAnswerResponse)
    async def answer_memory(
        request: MemoryAnswerRequest,
        db: Annotated[Database, Depends(get_database)],
    ) -> MemoryAnswerResponse:
        return await MemoryAnswerService(db, app.state.provider, app_settings).answer(request)

    @app.get("/api/v1/providers", response_model=list[ProviderInfo])
    async def list_providers() -> list[ProviderInfo]:
        return [
            ProviderInfo(
                name=app.state.provider.provider_name,
                model=app.state.provider.model_id,
                base_url=getattr(app.state.provider, "base_url", None),
                configured=app.state.provider.provider_name == "mock"
                or bool(app_settings.model_base_url),
            )
        ]

    @app.post("/api/v1/providers/test", response_model=ProviderTestResponse)
    async def test_provider() -> ProviderTestResponse:
        try:
            await app.state.provider.healthcheck()
        except Exception as exc:
            raise map_provider_error(exc) from exc
        return ProviderTestResponse(
            ok=True,
            provider=app.state.provider.provider_name,
            model=app.state.provider.model_id,
            detail="connection ok",
        )

    @app.get("/api/v1/usage/summary")
    async def usage_summary(db: Annotated[Database, Depends(get_database)]) -> dict:
        return db.usage_summary()

    return app


app = create_app()
