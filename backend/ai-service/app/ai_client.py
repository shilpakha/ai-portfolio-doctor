
from openai import AsyncOpenAI
from .config import settings


def get_ai_client():
    if settings.AI_PROVIDER != "openai":
        raise ValueError("Unsupported AI provider")

    if not settings.OPENAI_API_KEY:
        raise ValueError("OPENAI_API_KEY is not configured")

    return AsyncOpenAI(
        api_key=settings.OPENAI_API_KEY,
        timeout=settings.OPENAI_TIMEOUT_SECONDS,
    )
