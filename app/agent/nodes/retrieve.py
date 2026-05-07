"""
app/agent/nodes/retrieve.py

Нода 5: retrieval документов из Knowledge Base.

Получает retriever через closure в graph.py (dependency injection).
Не импортирует конкретную реализацию -- зависит только от Retriever Protocol.

Логика retriever'а (в app/rag/retriever.py):
  1. Фильтр по topic (тема запроса).
  2. Если topic страно-зависимый И country=None --> возвращает пустой список.
     (Этот случай уже обработан нодой check_ambiguity --> сюда не дойдём.)
  3. Если topic страно-зависимый И country задана --> фильтр по country.
  4. Token-overlap scoring --> top_k документов.
"""


from __future__ import annotations

from app.agent.state import AgentState
from app.domain.interfaces.retriever import Retriever


def retrieve_documents(state: AgentState, retriever: Retriever) -> AgentState:
    """
    Вызывает retriever и сохраняет найденные документы в state.

    .get() с дефолтами -- защита от KeyError (TypedDict с total=False).
    """
    docs = retriever.retrieve(
        topic=state.get("retrieval_topic", "unknown"),
        country=state.get("country"),
        query=state.get("message", ""),
    )

    state["documents"] = docs
    return state


    