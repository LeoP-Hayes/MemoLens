import time
from datetime import datetime
from pathlib import Path

from app.config import Settings
from app.db import Database, utc_now
from app.domain import EventRecord
from app.errors import AppError, map_provider_error
from app.prompts import get_event_extraction_prompt
from app.providers.base import EventAssetInput, MultimodalModelClient
from app.schemas import EventExtractionRequest, EventExtractionResponse
from app.sequence import add_captured_at_sequence_edges


class EventExtractionService:
    def __init__(
        self, database: Database, provider: MultimodalModelClient, settings: Settings
    ) -> None:
        self.database = database
        self.provider = provider
        self.settings = settings

    def _load_assets(self, asset_ids: list[str]) -> list[EventAssetInput]:
        assets: list[EventAssetInput] = []
        for position, asset_id in enumerate(asset_ids):
            asset = self.database.get_asset(asset_id)
            if not asset:
                raise AppError(404, "asset_not_found", f"素材不存在：{asset_id}", False)
            path = Path(asset["processed_path"])
            if not path.is_file():
                raise AppError(409, "asset_file_missing", f"素材文件缺失：{asset_id}", False)
            captured_at = (
                datetime.fromisoformat(asset["captured_at"]) if asset["captured_at"] else None
            )
            assets.append(
                EventAssetInput(
                    asset_id=asset_id,
                    path=path,
                    position=position,
                    captured_at=captured_at,
                )
            )
        return assets

    async def extract(self, request: EventExtractionRequest) -> EventExtractionResponse:
        assets = self._load_assets(request.asset_ids)
        try:
            prompt = get_event_extraction_prompt(self.settings.event_extraction_prompt_version)
        except ValueError as exc:
            raise AppError(
                500,
                "event_prompt_not_found",
                "事件抽取提示词版本配置无效",
                False,
            ) from exc

        started = time.perf_counter()
        try:
            result = await self.provider.extract_events(assets, prompt)
        except Exception as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            mapped = map_provider_error(exc)
            self._record(assets, latency_ms, "failed", mapped.code)
            raise mapped from exc

        # Asset metadata is trusted independently of the model/provider. Applying
        # this at the service boundary keeps Mock, fallback and real providers on
        # the same ordering contract.
        result.output = add_captured_at_sequence_edges(result.output, assets)

        input_asset_ids = {asset.asset_id for asset in assets}
        referenced_asset_ids = {
            source_id for event in result.output.events for source_id in event.source_ids
        }
        if not referenced_asset_ids.issubset(input_asset_ids):
            error = AppError(
                502,
                "invalid_model_citation",
                "模型返回了无效的素材引用",
                True,
            )
            self._record(assets, (time.perf_counter() - started) * 1000, "failed", error.code)
            raise error

        try:
            event_ids = self.database.insert_events(
                [event.model_dump(mode="json") for event in result.output.events]
            )
            stored_events = [self.database.get_event(event_id) for event_id in event_ids]
            if any(stored is None for stored in stored_events):
                raise RuntimeError("one or more persisted events cannot be read")
            records = [EventRecord.model_validate(stored) for stored in stored_events]
        except Exception as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            self._record(assets, latency_ms, "failed", "internal_error")
            raise AppError(
                500,
                "internal_error",
                "事件保存失败，请稍后重试",
                True,
            ) from exc

        latency_ms = (time.perf_counter() - started) * 1000
        estimated_cost_usd = result.estimated_cost_usd
        if estimated_cost_usd is None and result.input_tokens is not None:
            estimated_cost_usd = (
                result.input_tokens * self.settings.model_input_cost_per_million_usd
                + (result.output_tokens or 0) * self.settings.model_output_cost_per_million_usd
            ) / 1_000_000
        self._record(
            assets,
            latency_ms,
            "succeeded",
            None,
            result.input_tokens,
            result.output_tokens,
            estimated_cost_usd,
        )
        return EventExtractionResponse(
            events=records,
            insufficient_evidence=result.output.insufficient_evidence,
            uncertainty=result.output.uncertainty,
            provider=self.provider.provider_name,
            model=self.provider.model_id,
            prompt_version=prompt.version,
            extraction_strategy=result.extraction_strategy,
            latency_ms=latency_ms,
        )

    def _record(
        self,
        assets: list[EventAssetInput],
        latency_ms: float,
        call_status: str,
        error_code: str | None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        estimated_cost_usd: float | None = None,
    ) -> None:
        self.database.record_call(
            {
                "provider": self.provider.provider_name,
                "model": self.provider.model_id,
                "asset_count": len(assets),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "latency_ms": latency_ms,
                "cache_hit": 0,
                "estimated_cost_usd": estimated_cost_usd,
                "status": call_status,
                "error_code": error_code,
                "created_at": utc_now(),
            }
        )
