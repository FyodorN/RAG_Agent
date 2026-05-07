"""
app/agent/nodes/load_context.py

Нода 1: загрузка SessionContext из хранилища.

Почему первая нода?
  Все последующие ноды должны иметь доступ к контексту сессии:
  - detect_intent использует session.last_country как fallback для страны;
  - update_memory обновляет тот же объект.

Async: MemoryStore.get() -- async (готовность к Redis без правки ноды).

Зависимость (memory) захвачена через closure в graph.py, а не передана
как глобальная переменная -- это обеспечивает тестируемость
"""


from __future__ import annotations

from app.agent.state import AgentState
from app.domain.interfaces.memory import MemoryStore


async def load_context(state: AgentState, memory: MemoryStore) -> AgentState:
    """
    Загружает SessionContext по session_id из хранилища.

    InMemoryMemoryStore.get() автоматически создаёт новую сессию если
    она не существует (auto-create), поэтому проверка на None не нужна.
    """
    session = await memory.get(state["session_id"])
    state["session"] = session
    return state