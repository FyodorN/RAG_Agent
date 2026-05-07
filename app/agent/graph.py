"""
app/agent/graph.py

Сборка LangGraph StateGraph -- явный workflow агента.

Порядок нод:
  load_context --> detect_intent --> memory --> check_ambiguity
                                               ↓              ↓
                                        clarification       retrieve
                                               ↓              ↓
                                            format         generate
                                                              ↓         ↓
                                                          not_found   validate
                                                              ↓         ↓
                                                           format    format --> END

Почему closures, а не functools.partial для async-нод?
  asyncio.iscoroutinefunction(partial(async_func)) возвращает False в Python 3.12.
  LangGraph определяет async-ноду именно через iscoroutinefunction.
  Closure async def _node(state): ... --> iscoroutinefunction --> True. Корректно.

MemorySaver:
  Checkpointer LangGraph для хранения состояния графа по thread_id.
  В текущем дизайне каждый запрос создаёт новый ChatUseCase --> новый MemorySaver.
  Реальная персистентность между запросами -- через InMemoryMemoryStore, в dependencies.py.
  Для cross-process persistence: заменить MemorySaver на AsyncRedisSaver
"""


from __future__ import annotations

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from app.agent.state import AgentState
from app.agent.nodes.load_context import load_context
from app.agent.nodes.detect_intent import detect_intent_and_slots
from app.agent.nodes.check_ambiguity import check_ambiguity
from app.agent.nodes.retrieve import retrieve_documents
from app.agent.nodes.generate import generate_answer
from app.agent.nodes.validate import validate_grounding
from app.agent.nodes.format import format_response
from app.agent.nodes.memory import update_memory
from app.domain.interfaces.llm import LLMProvider
from app.domain.interfaces.memory import MemoryStore
from app.domain.interfaces.retriever import Retriever


def build_graph(
    retriever: Retriever,
    memory: MemoryStore,
    llm: LLMProvider | None = None,
):
    """
    Собирает и компилирует граф агента.

    Args:
        retriever: реализация Retriever (InMemoryRetriever; в будущем -- vector).
        memory:    реализация MemoryStore (InMemoryMemoryStore; в будущем -- Redis).
        llm:       LLM-провайдер; None = детерминированный baseline (без API-вызова).

    Returns:
        Скомпилированный граф для вызова через .ainvoke().
    """

    builder = StateGraph(AgentState)

    # ─── Async closures для нод с зависимостями ───────────────────────
    # Закрываем (capture) retriever, memory, llm в closures вместо partial()
    # чтобы LangGraph корректно определял async-ноды через iscoroutinefunction.

    async def _load_context(state: AgentState) -> AgentState:
        """Closure: загрузка SessionContext (async I/O --> memory)."""
        return await load_context(state, memory)

    async def _update_memory(state: AgentState) -> AgentState:
        """Closure: сохранение last_country в SessionContext (async I/O --> memory)."""
        return await update_memory(state, memory)

    def _retrieve(state: AgentState) -> AgentState:
        """Closure: детерминированный retrieval (sync, нет I/O)."""
        return retrieve_documents(state, retriever)

    async def _generate(state: AgentState) -> AgentState:
        """Closure: генерация ответа (async I/O --> LLM)."""
        return await generate_answer(state, llm)

    # ─── Регистрация нод ──────────────────────────────────────────────
    builder.add_node("load_context", _load_context)          # async
    builder.add_node("detect_intent", detect_intent_and_slots)  # sync
    builder.add_node("memory", _update_memory)               # async
    builder.add_node("check_ambiguity", check_ambiguity)     # sync
    builder.add_node("retrieve", _retrieve)                  # sync
    builder.add_node("generate", _generate)                  # async
    builder.add_node("validate", validate_grounding)          # sync
    builder.add_node("format", format_response)               # sync

    # ─── Точка входа ──────────────────────────────────────────────────
    builder.set_entry_point("load_context")

    # ─── Линейный поток ───────────────────────────────────────────────
    builder.add_edge("load_context", "detect_intent")
    builder.add_edge("detect_intent", "memory")
    builder.add_edge("memory", "check_ambiguity")

    # ─── Ветвление: уточнение and retrieval ────────────────────────────
    # requires_country=True AND country=None --> clarification branch (без LLM).
    builder.add_conditional_edges(
        "check_ambiguity",
        lambda s: "clarification" if s.get("needs_clarification") else "ok",
        {
            "clarification": "format",  # --> format --> END (без retrieval и LLM)
            "ok": "retrieve",
        },
    )

    builder.add_edge("retrieve", "generate")

    # ─── Ветвление: not_found and validate ────────────────────────────
    # generate ставит status=not_found если retriever вернул пустой список.
    builder.add_conditional_edges(
        "generate",
        lambda s: "not_found" if s.get("status") == "not_found" else "ok",
        {
            "not_found": "format",   # --> format --> END (без validate)
            "ok": "validate",
        },
    )

    builder.add_edge("validate", "format")
    builder.add_edge("format", END)

    # MemorySaver -- in-memory checkpointer LangGraph.
    # Нужен для передачи thread_id через config["configurable"]["thread_id"].
    return builder.compile(checkpointer=MemorySaver())



"""
Проверка работы:

тест руками:

graph = build_graph(retriever, memory)

# 1
graph.invoke({
    "message": "Расскажи про Германию",
    "session_id": "1"
})

# 2
result = graph.invoke({
    "message": "Какая там стипендия?",
    "session_id": "1"
})


Ожидаем:
status = "answered"

"""