import hashlib
import json
import time
from pathlib import Path

from app.config import Settings
from app.db import Database, utc_now
from app.errors import AppError, map_provider_error
from app.providers.base import MultimodalModelClient
from app.schemas import QARequest, QAResponse


class QAService:
    def __init__(
        self, database: Database, provider: MultimodalModelClient, settings: Settings
    ) -> None:
        self.database = database
        self.provider = provider
        self.settings = settings

    def _load_assets(self, asset_ids: list[str]) -> list[tuple[dict, Path]]:
        assets: list[tuple[dict, Path]] = []
        for asset_id in asset_ids:
            asset = self.database.get_asset(asset_id)
            if not asset:
                raise AppError(404, "asset_not_found", f"素材不存在：{asset_id}", False)
            path = Path(asset["processed_path"])
            if not path.is_file():
                raise AppError(409, "asset_file_missing", f"素材文件缺失：{asset_id}", False)
            assets.append((asset, path))
        return assets

    def _cache_key(self, request: QARequest, assets: list[tuple[dict, Path]]) -> str:
        canonical = {
            "provider": self.provider.provider_name,
            "model": self.provider.model_id,
            "prompt_version": self.settings.prompt_version,
            "question": request.question.strip(),
            "asset_hashes": [asset["sha256"] for asset, _ in assets],
            "max_output_tokens": self.settings.model_max_output_tokens,
        }
        return hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest()

    async def answer(self, request: QARequest) -> QAResponse:
        assets = self._load_assets(request.asset_ids)
        cache_key = self._cache_key(request, assets)
        cached = self.database.get_cache(cache_key)
        if cached:
            self._record(assets, 0, True, "succeeded", None, 0, 0, 0)
            return QAResponse.model_validate({**cached, "cached": True, "latency_ms": 0})

        started = time.perf_counter()
        try:
            result = await self.provider.answer(
                request.question, [(asset["id"], path) for asset, path in assets]
            )
        except Exception as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            mapped = map_provider_error(exc)
            self._record(assets, latency_ms, False, "failed", mapped.code)
            raise mapped from exc
        latency_ms = (time.perf_counter() - started) * 1000
        response = QAResponse(
            **result.answer.model_dump(),
            provider=self.provider.provider_name,
            model=self.provider.model_id,
            cached=False,
            latency_ms=latency_ms,
        )
        estimated_cost_usd = result.estimated_cost_usd
        if estimated_cost_usd is None and result.input_tokens is not None:
            estimated_cost_usd = (
                result.input_tokens * self.settings.model_input_cost_per_million_usd
                + (result.output_tokens or 0) * self.settings.model_output_cost_per_million_usd
            ) / 1_000_000
        self.database.put_cache(
            cache_key, response.model_dump(mode="json", exclude={"cached", "latency_ms"})
        )
        self._record(
            assets,
            latency_ms,
            False,
            "succeeded",
            None,
            result.input_tokens,
            result.output_tokens,
            estimated_cost_usd,
        )
        return response

    def _record(
        self,
        assets: list[tuple[dict, Path]],
        latency_ms: float,
        cache_hit: bool,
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
                "cache_hit": int(cache_hit),
                "estimated_cost_usd": estimated_cost_usd,
                "status": call_status,
                "error_code": error_code,
                "created_at": utc_now(),
            }
        )
