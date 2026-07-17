from app.config import Settings
from app.providers.base import MultimodalModelClient
from app.providers.mock import MockClient
from app.providers.openai_compatible import OpenAICompatibleClient


def create_provider(settings: Settings) -> MultimodalModelClient:
    if settings.provider == "mock":
        return MockClient(settings.model_id)
    if settings.provider in {"openai_compatible", "minicpm_v"}:
        client = OpenAICompatibleClient(
            base_url=settings.model_base_url,
            api_key=settings.model_api_key,
            model_id=settings.model_id,
            timeout_seconds=settings.model_timeout_seconds,
            max_output_tokens=settings.model_max_output_tokens,
        )
        if settings.provider == "minicpm_v":
            client.provider_name = "minicpm_v"
        return client
    raise ValueError(f"Unsupported provider: {settings.provider}")
