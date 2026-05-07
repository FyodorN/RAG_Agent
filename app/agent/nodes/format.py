"""
app/agent/nodes/format.py

Нода 8 (финальная): формирует итоговый response dict из state.

Вызывается в трёх ветках графа:
  - clarification: needs_clarification=True --> нет retrieval/LLM
  - not_found:     status="not_found"       --> после generate (нет документов)
  - answered:      status="answered"        --> после validate

Контракт API (из API_CONTRACT):
  Поле "answer" всегда строка:
    clarification --> текст уточняющего вопроса
    not_found     --> "В базе знаний нет информации по этому вопросу."
    answered      --> сгенерированный ответ

Sync нода: только упаковка данных.
"""


from __future__ import annotations

from app.agent.state import AgentState


def format_response(state: AgentState) -> AgentState:
    """
    Упаковывает поля state в итоговый dict state["response"].
    ChatUseCase.execute() возвращает именно этот dict --> API endpoint.
    """

    needs_clarification = state.get("needs_clarification", False)

    # --- Определяем текст ответа ---
    # В режиме clarification answer не генерировался -->
    # используем clarification_question как человекочитаемый ответ
    if needs_clarification:
        answer = state.get(
            "clarification_question",
            "Уточните, пожалуйста, для какой страны вас интересует информация.",
        )
    else:
        answer = state.get("answer") or ""

    # --- Собираем sources ---
    # Sources доступны только для answered-ответов (documents заполнены).
    # Для clarification и not_found -- пустой список (нет документов)
    sources = [
        {
            "file": rd.document.source,
            "snippet": rd.document.snippet(),
        }
        for rd in state.get("documents", [])
    ]

    # --- Финальный response dict ---
    # Структура строго соответствует ChatResponse Pydantic-схеме в api/chat.py
    state["response"] = {
        "answer": answer,
        "status": state.get("status", "not_found"),
        "need_clarification": needs_clarification,
        "clarification_question": state.get("clarification_question"),
        "sources": sources,
        "session_id": state["session_id"],
    }

    return state


    