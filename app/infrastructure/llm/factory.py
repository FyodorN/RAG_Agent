"""
app/infrastructure/llm/factory.py

Фабрика LLM-провайдеров.

Выбирает реализацию по LLM_PROVIDER из конфига:
  openai --> OpenAICompatibleProvider  (реальный API, нужен ключ)
  fake   --> FakeLLMProvider           (тесты / демо без ключа)

Зачем фабрика, а не прямой import?
  Единственное место, где код знает о конкретных провайдерах.
  Агент, use-case, ноды графа -- все зависят только от BaseLLMProvider/LLMProvider.
  Добавить нового провайдера = добавить elif здесь + новый файл.

Примечание:
Все переменные LLM провайдера задаются через корневой .env (смотреть .env.example).
"""


from __future__ import annotations

from app.config import AppSettings
from app.infrastructure.llm.base import BaseLLMProvider
from app.infrastructure.llm.fake import FakeLLMProvider
from app.infrastructure.llm.openai import OpenAICompatibleProvider


class LLMFactory:

    @staticmethod
    def create(settings: AppSettings) -> BaseLLMProvider:
        """
        Создаёт LLM-провайдер по settings.llm_provider.

        settings передаётся явно (не os.getenv напрямую) -- это позволяет
        в тестах переопределить настройки без изменения окружения.
        """
        if settings.llm_provider == "openai":
            return OpenAICompatibleProvider()

        # Fallback: FakeLLMProvider -- безопасен без API-ключа.
        # Используется при LLM_PROVIDER=fake (дефолт в .env для разработки)
        return FakeLLMProvider()

