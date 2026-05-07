"""
app/domain/interfaces/llm.py

Контракт (Protocol) LLM-провайдера.

Зачем отдельный Protocol?
  Агент и use-case зависят ТОЛЬКО от этого интерфейса, не от OpenAI SDK.
  Это позволяет:
    - менять провайдера через .env (LLM_PROVIDER=openai|fake);
    - подменять на FakeLLMProvider в тестах без сети;
    - добавлять Anthropic, Ollama и другие без правки агента.

Формат messages:
  OpenAI-compatible list[dict]: [{"role": "system"|"user", "content": "..."}]
  Это стандарт, поддерживаемый большинством провайдеров.
"""


from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class LLMProvider(Protocol):
    """
    Минимальный async-интерфейс LLM для агента.
    Единственный метод -- generate().
    """

    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> str:
        """
        Вызвать LLM и получить текстовый ответ.

        Args:
            messages: список сообщений в OpenAI-формате.
                      [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}]
            temperature: 0.0 -- детерминированный режим (обязательно для RAG).
            max_tokens: лимит длины ответа; None = провайдер выбирает сам.

        Returns:
            Текст ответа LLM.

        Raises:
            LLMProviderError: при сетевых сбоях, таймауте, неверном ключе.
        """
        ...