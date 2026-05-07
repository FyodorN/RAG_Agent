"""
app/agent/state.py

AgentState -- единственный источник истины внутри LangGraph-графа.

Каждая нода получает state и возвращает обновлённый state.
TypedDict с total=False: все поля опциональны (не все заданы с самого начала).

Жизненный цикл state в одном запросе:
  Вход:   {message, session_id}           <--- из use_case.execute()
  После load_context:  + session
  После detect_intent: + intent_topic, retrieval_topic, country, requires_country
  После check_ambiguity: + needs_clarification, clarification_question
  После retrieve: + documents
  После generate: + answer, status
  После format:   + response              <--- возвращается как результат
"""


from __future__ import annotations

from typing import TypedDict

from app.domain.models.chat import SessionContext
from app.domain.models.document import RetrievedDocument


class AgentState(TypedDict, total=False):
    # ── Вход от пользователя ──────────────────────────────────────────
    message: str         # текст запроса
    session_id: str      # идентификатор сессии (= LangGraph thread_id)
    request_id: str      # чтоб прикинуть  request_id в use_case / LLM. Тогда каждая нода может логировать state.get("request_id").

    # ── Контекст сессии (загружается нодой load_context) ─────────────
    session: SessionContext  # содержит last_country для multi-turn

    # ── Результат intent-detection ────────────────────────────────────
    intent_topic: str        # "stipend" | "tax" | "deadlines" | ...
    retrieval_topic: str     # тема для retriever'а: "country_rules" | "deadlines" | ...
    country: str | None      # "germany" | "france" | None
    requires_country: bool   # True = тема зависит от страны

    # ── Флаги ветвления графа ─────────────────────────────────────────
    needs_clarification: bool       # True --> ветка clarification
    clarification_question: str | None  # текст вопроса пользователю

    # ── Retrieval ─────────────────────────────────────────────────────
    documents: list[RetrievedDocument]  # найденные документы

    # ── Генерация ─────────────────────────────────────────────────────
    answer: str | None   # текст ответа (или None до generate)
    status: str          # "answered" | "needs_clarification" | "not_found"

    # ── Финальный ответ (формируется нодой format_response) ──────────
    response: dict       # dict с полями ChatResponse (возвращается API)