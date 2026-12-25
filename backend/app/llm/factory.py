from app.core.config import Settings
from app.llm.base import LLMProvider
from app.llm.groq_provider import GroqProvider
from app.llm.mock_provider import MockProvider


def build_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockProvider()
    key = settings.groq_api_key.get_secret_value() if settings.groq_api_key else ""
    return GroqProvider(key, timeout=settings.llm_timeout_seconds)
