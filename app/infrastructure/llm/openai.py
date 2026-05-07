"""
app/infrastructure/llm/openai.py

OpenAI-compatible async LLM-провайдер.

Работает с любым OpenAI-совместимым API:
  - OpenAI (api.openai.com)             --> OPENAI_BASE_URL не нужен
  - Azure OpenAI                        --> OPENAI_BASE_URL=<azure endpoint>
  - vLLM / LM Studio / Ollama           --> OPENAI_BASE_URL=http://localhost:1234/v1
  - Любой другой OpenAI-compatible      --> задать OPENAI_BASE_URL

Конфигурация через .env (см. .env.example):
  LLM_PROVIDER=openai
  OPENAI_API_KEY=sk-...
  OPENAI_MODEL=gpt-4o-mini
  OPENAI_BASE_URL=        (опционально. пусто = официальный OpenAI)
  LLM_TEMPERATURE=0.0
  LLM_TIMEOUT_SECONDS=30
"""


from __future__ import annotations

from openai import AsyncOpenAI

from app.config import get_settings
from app.core.exceptions import LLMProviderError
from app.core.logging import get_logger
from app.infrastructure.llm.base import BaseLLMProvider

logger = get_logger(__name__)


class OpenAICompatibleProvider(BaseLLMProvider):
    """
    Async-провайдер для OpenAI Chat Completions API.

    AsyncOpenAI -- не блокирует event loop при HTTP-запросах.
    Важно: использует timeout из config, чтобы один "зависший" LLM-запрос
    не блокировал весь сервис
    """

    def __init__(self) -> None:
        settings = get_settings()

        # Создаём один async-клиент на весь жизненный цикл провайдера.
        # base_url=None --> стандартный OpenAI endpoint (api.openai.com/v1)
        self._client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url or None,
            timeout=settings.llm_timeout_seconds,
        )
        self._model = settings.openai_model
        self._default_temperature = settings.llm_temperature


    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """
        Вызывает OpenAI Chat Completions и возвращает текст ответа.

        При любой ошибке (сеть, rate limit, неверный ключ) оборачивает
        в LLMProviderError --> вызывающий код не зависит от openai-специфики
        """
        effective_temp = temperature if temperature is not None else self._default_temperature

        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=messages,  # type: ignore[arg-type]
                temperature=effective_temp,
                max_tokens=max_tokens,
            )
            content = response.choices[0].message.content or ""
            logger.debug(
                "llm_generated",
                extra={
                    "model": self._model,
                    "tokens": response.usage.total_tokens if response.usage else "?",
                },
            )
            return content

        except Exception as exc:
            # Оборачиваем openai-ошибку в доменное исключение,
            # Так агент не импортирует openai SDK напрямую
            raise LLMProviderError(
                f"OpenAI request failed: {exc}",
                details={"model": self._model},
            ) from exc