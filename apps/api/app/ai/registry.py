from app.ai.exceptions import AIProviderError
from app.ai.providers.base import LLMProvider
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.mock import MockProvider
from app.ai.providers.openai import OpenAIProvider
from app.core.config import Settings, get_settings

SUPPORTED_PROVIDERS = ("mock", "gemini", "openai")


def build_provider(provider_name: str, settings: Settings | None = None) -> LLMProvider:
    """Instantiate the configured provider adapter. Fails loudly on unknown providers."""
    cfg = settings or get_settings()
    normalized = (provider_name or "").strip().lower()

    if normalized == "mock":
        return MockProvider()
    if normalized == "gemini":
        return GeminiProvider(
            api_key=cfg.GEMINI_API_KEY,
            base_url=cfg.GEMINI_API_BASE_URL,
            timeout_seconds=cfg.AI_REQUEST_TIMEOUT_SECONDS,
        )
    if normalized == "openai":
        return OpenAIProvider(
            api_key=cfg.OPENAI_API_KEY,
            base_url=cfg.OPENAI_API_BASE_URL,
            timeout_seconds=cfg.AI_REQUEST_TIMEOUT_SECONDS,
        )
    raise AIProviderError(
        f"Unsupported AI provider '{provider_name}'. Supported: {', '.join(SUPPORTED_PROVIDERS)}.",
        code="unsupported_provider",
        retryable=False,
    )
