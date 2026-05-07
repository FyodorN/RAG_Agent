"""
app/agent/nodes/check_ambiguity.py

Нода 4: проверка неоднозначности -- нужна ли страна?

Логика:
  requires_country=True  AND  country=None  --> нужно уточнение
  requires_country=False OR   country!=None --> продолжаем к retrieval

Это ключевой критерий MVP:
  Вопрос "Какая стипендия?" без страны --> needs_clarification=True.
  Ни Германия, ни Франция не выбираются случайно.

К этому моменту state["country"] уже включает fallback из session.last_country
(выполнен в detect_intent), поэтому вопрос задаётся только если страна
не указана НИ в текущем сообщении, НИ в истории сессии.
"""


from __future__ import annotations

from app.agent.state import AgentState
from app.core.constants import CLARIFICATION_COUNTRY


def check_ambiguity(state: AgentState) -> AgentState:
    """
    Устанавливает флаг needs_clarification и заготавливает текст вопроса.

    Используем .get() с дефолтами: TypedDict с total=False допускает
    отсутствие любого поля, прямой доступ state["key"] вызовет KeyError.
    """
    requires_country = state.get("requires_country", False)
    country = state.get("country")

    if requires_country and country is None:
        # Страна нужна, но не известна -- запрашиваем уточнение
        state["needs_clarification"] = True
        state["clarification_question"] = CLARIFICATION_COUNTRY
        state["status"] = "needs_clarification"
    else:
        state["needs_clarification"] = False

    return state

