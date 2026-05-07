"""
app/application/use_cases/chat.py

Use-case: обработка одного сообщения чат-бота.

Уровень application -- тонкая прослойка между API и агентом:
  1. Принимает message + session_id от API.
  2. Собирает initial state.
  3. Вызывает LangGraph граф через ainvoke (async).
  4. Возвращает response dict для API.

Почему ainvoke (а не invoke)?
  FastAPI работает в async event loop.
  Синхронный invoke заблокировал бы event loop на время ожидания LLM/Memory I/O.
  ainvoke -- non-blocking: event loop свободен для других запросов.

thread_id = session_id:
  LangGraph checkpointer хранит state графа по thread_id.
  Разные session_id --> изолированные потоки --> не смешиваются диалоги пользователей.
"""


from __future__ import annotations

from app.agent.graph import build_graph
from app.domain.interfaces.llm import LLMProvider
from app.domain.interfaces.memory import MemoryStore
from app.domain.interfaces.retriever import Retriever


class ChatUseCase:
    """
    Оркестрирует один chat-запрос через LangGraph-граф.

    Граф собирается один раз при создании экземпляра use-case.
    Зависимости (retriever, memory, llm) захватываются в closures внутри build_graph.
    """

    def __init__(
        self,
        *,
        retriever: Retriever,
        memory: MemoryStore,
        llm: LLMProvider | None = None,
    ) -> None:
        self._graph = build_graph(retriever, memory, llm)

    async def execute(
        self,
        *,
        message: str,
        session_id: str,
    ) -> dict:
        """
        Обрабатывает сообщение пользователя.

        Args:
            message:    текст запроса.
            session_id: идентификатор сессии (= LangGraph thread_id).

        Returns:
            dict с полями ChatResponse:
            {answer, status, need_clarification, clarification_question, sources, session_id}
        """
        initial_state = {
            "message": message,
            "session_id": session_id,
        }

        # config["configurable"]["thread_id"] -- обязательный параметр LangGraph
        # при компиляции с checkpointer. Связывает запрос с конкретной сессией.
        result = await self._graph.ainvoke(
            initial_state,
            config={
                "configurable": {
                    "thread_id": session_id,
                }
            },
        )

        # result["response"] -- финальный dict, собранный нодой format_response
        return result["response"]


        