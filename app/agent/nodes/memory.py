"""
app/agent/nodes/memory.py

Нода 3: сохранение обновлённого SessionContext.

Место в графе: после detect_intent, ДО check_ambiguity.
Порядок важен: к моменту check_ambiguity session.last_country уже обновлена.

Это корректно для сценария:
    1-й запрос: "Расскажи про Германию" --> last_country="germany" сохранена
    2-й запрос: "Какая там стипендия?" --> detect_intent читает last_country из сессии

Что сохраняем?
  Только last_country -- минимально необходимый контекст для multi-turn.
  История сообщений управляется через LangGraph MemorySaver checkpointer отдельно.

Async: MemoryStore.save() -- async.
"""


from __future__ import annotations

from app.agent.state import AgentState
from app.domain.interfaces.memory import MemoryStore


async def update_memory(state: AgentState, memory: MemoryStore) -> AgentState:
    """
    Обновляет last_country в SessionContext, если страна найдена.

    Не затираем last_country если country=None в текущем сообщении --
    сохраняем страну из предыдущих ходов (это и есть multi-turn логика)
    """
    session = state["session"]  # загружена нодой load_context

    # Обновляем только если страна явно указана в текущем запросе
    if state.get("country"):
        session.last_country = state["country"]

    await memory.save(session)
    return state