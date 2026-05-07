"""
app/infrastructure/llm/fake.py

FakeLLMProvider -- тестовый провайдер без сети.

Цели:
  - Тесты не зависят от внешнего API (нет сети -> не нужен ключ).
  - Детерминированный вывод: зная вход, знаем выход.
  - Мгновенно (нет latency).

Включается через LLM_PROVIDER=fake в .env.
По умолчанию в .env (тестовая среда) стоит именно fake.
"""

from __future__ import annotations

from app.infrastructure.llm.base import BaseLLMProvider


class FakeLLMProvider(BaseLLMProvider):
    """
    Возвращает предсказуемый ответ на основе последнего сообщения от Пользователя.
    Позволяет тестам проверить, что правильный контент был передан в LLM
    """

    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> str:
        # Берём последнее user-сообщение для формирования ответа.
        # reversed() -- ищем с конца (наиболее актуальное сообщение).
        user_content = next(
            (m["content"] for m in reversed(messages) if m["role"] == "user"),
            "no user message",
        )
        # Урезаем до 150 символов чтобы ответ был компактным в логах
        return f"[FAKE_LLM]: {user_content[:150]}"