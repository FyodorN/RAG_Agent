"""
app/agent/nodes/validate.py

Нода 7: валидация grounding -- числовая проверка ответа.

Зачем?
  LLM может вспомнить число из обучающих данных, которого нет в контексте.
  Пример нарушения: в документе "1300 евро", LLM написала "1200 евро".
  Числовая проверка -- самая надёжная и простая защита против этого.

Алгоритм:
  1. Собрать все числа из retrieved-документов (context_numbers).
  2. Собрать все числа из ответа (answer_numbers).
  3. Если в ответе есть число, которого нет в контексте --> grounding violation.
     Ответ заменяется на ANSWER_NOT_FOUND (безопасный fallback).

Ограничение MVP:
  Проверяются только числа, не факты целиком.
  Для production можно добавить NLI-модель (Natural Language Inference).

Sync нода: никакого I/O.
"""


from __future__ import annotations

import re

from app.agent.state import AgentState
from app.core.constants import ANSWER_NOT_FOUND
from app.core.logging import get_logger

logger = get_logger(__name__)

# Регулярное выражение для поиска чисел (целые и десятичные)
_NUMBER_RE = re.compile(r"\d+")


def _extract_numbers(text: str) -> set[str]:
    """Возвращает множество всех числовых последовательностей из текста"""
    return set(_NUMBER_RE.findall(text))


def validate_grounding(state: AgentState) -> AgentState:
    """
    Проверяет, что числа в ответе присутствуют в retrieved-контексте.

    Не трогает ответ если документов нет или ответ пустой
    (эти случаи уже обработаны предыдущими нодами)
    """
    answer = state.get("answer", "")
    docs = state.get("documents", [])

    # Нечего валидировать -- пропускаем
    if not answer or not docs:
        return state

    # Числа из всех retrieved документов
    context_text = " ".join(rd.document.content for rd in docs)
    context_numbers = _extract_numbers(context_text)

    # Числа в сгенерированном ответе
    answer_numbers = _extract_numbers(answer)

    # Числа из ответа, которых НЕТ в контексте = потенциальные галлюцинации
    hallucinated = answer_numbers - context_numbers

    if hallucinated:
        logger.warning(
            "grounding_violation",
            extra={
                "session_id": state.get("session_id"),
                "hallucinated_numbers": sorted(hallucinated),
                "context_numbers": sorted(context_numbers),
            },
        )
        # Заменяем ненадёжный ответ на безопасный fallback
        state["answer"] = ANSWER_NOT_FOUND
        state["status"] = "not_found"

    return state


    