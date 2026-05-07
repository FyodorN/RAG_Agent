"""
app/infrastructure/llm/base.py

Абстрактный базовый класс для LLM-провайдеров.

Зачем BaseLLMProvider если есть LLMProvider Protocol?
  Protocol описывает контракт для type-checker (duck typing).
  BaseLLMProvider -- явный ABC: если подкласс не реализует generate(),
  получаем TypeError при инстанциировании (а не загадочную ошибку позже).

Сигнатура generate() должна точно совпадать с LLMProvider Protocol.
"""


from __future__ import annotations

from abc import ABC, abstractmethod


class BaseLLMProvider(ABC):
    """
    Базовый класс. Все провайдеры наследуют его и реализуют generate().
    Использует messages в OpenAI-формате -- это де-факто стандарт среди LLM API.
    """

    @abstractmethod
    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> str:
        """
        Args:
            messages: [{"role": "system"|"user"|"assistant", "content": "..."}]
            temperature: 0.0 для детерминированных RAG-ответов.
            max_tokens: None = провайдер выбирает лимит сам.

        Returns:
            Строка с текстом ответа.

        Raises:
            LLMProviderError: при любой ошибке провайдера.
        """
        ...