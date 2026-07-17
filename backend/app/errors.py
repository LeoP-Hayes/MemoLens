from dataclasses import dataclass

import httpx

from app.providers.openai_compatible import (
    InvalidModelCitationError,
    InvalidModelResponseError,
    ProviderModelUnavailableError,
    ProviderResponseError,
)


@dataclass(slots=True)
class AppError(Exception):
    status_code: int
    code: str
    message: str
    retryable: bool


def map_provider_error(exc: Exception) -> AppError:
    if isinstance(exc, httpx.TimeoutException):
        return AppError(504, "provider_timeout", "模型响应超时，请稍后重试", True)

    if isinstance(exc, httpx.HTTPStatusError):
        provider_status = exc.response.status_code
        if provider_status in {401, 403}:
            return AppError(502, "provider_auth_failed", "模型服务鉴权失败", False)
        if provider_status == 429:
            return AppError(429, "provider_rate_limited", "模型服务请求过于频繁", True)
        if provider_status >= 500:
            return AppError(503, "provider_unavailable", "模型服务暂时不可用", True)
        return AppError(502, "provider_rejected_request", "模型服务拒绝了请求", False)

    if isinstance(exc, httpx.RequestError):
        return AppError(503, "provider_unavailable", "无法连接模型服务", True)

    if isinstance(exc, InvalidModelCitationError):
        return AppError(502, "invalid_model_citation", "模型返回了无效的证据引用", True)

    if isinstance(exc, ProviderModelUnavailableError):
        return AppError(409, "provider_model_unavailable", "配置的模型当前不可用", False)

    if isinstance(exc, (InvalidModelResponseError, ProviderResponseError)):
        return AppError(502, "invalid_model_response", "模型返回了无效的结构化结果", True)

    return AppError(502, "provider_request_failed", "模型请求失败", True)
