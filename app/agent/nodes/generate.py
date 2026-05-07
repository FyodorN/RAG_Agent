"""
app/agent/nodes/generate.py

Нода 6: генерация ответа на основе retrieved документов.

Два режима:
  1. llm=None (детерминированный baseline):
     Возвращает content первого документа без вызова LLM.
     Используется когда LLM_PROVIDER не задан или в тестах с FakeLLMProvider.

  2. llm=<provider> (LLM-режим):
     Собирает структурированный контекст из найденных документов.
     Отправляет system-промпт + контекст + вопрос в LLM.
     При ошибке LLM -- graceful degradation к baseline.

Ключевой принцип (требование ТЗ):
  LLM НЕ вызывается если docs пустые -- нет контекста для grounded ответа.
  Вместо этого сразу устанавливается status=not_found.

Async: вызов LLM -- async I/O.


Ключевые улучшения:

lazy loading + кеш (чтобы не читать файл каждый раз)
чистое разделение prompt assembly
готово к расширению (few-shot / tool usage)
"""


from __future__ import annotations

from pathlib import Path
from functools import lru_cache

from app.agent.state import AgentState
from app.core.constants import ANSWER_NOT_FOUND
from app.core.logging import get_logger
from app.domain.interfaces.llm import LLMProvider

logger = get_logger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


@lru_cache(maxsize=10)
def load_prompt(name: str) -> str:
    path = PROMPTS_DIR / name
    return path.read_text(encoding="utf-8").strip()


async def generate_answer(
    state: AgentState,
    llm: LLMProvider | None = None,
) -> AgentState:

    docs = state.get("documents", [])

    # --- Случай 1: нет документов ---
    # Retriever вернул пустой список --> тема неизвестна или страна не та.
    # LLM не вызываем: не на чём генерировать grounded ответ.
    if not docs:
        state["answer"] = ANSWER_NOT_FOUND
        state["status"] = "not_found"
        return state

    # --- Случай 2: детерминированный baseline (llm=None) ---
    # Возвращаем content первого документа напрямую.
    # Используется при LLM_PROVIDER=fake или если LLM не подключён.
    if llm is None:
        state["answer"] = docs[0].document.content
        state["status"] = "answered"
        return state

    # --- Случай 3: LLM-генерация ---
    # Собираем контекст из найденных документов в структурированном виде.
    # Явное указание источника и страны помогает LLM не перепутать данные.
    context_parts = []
    for rd in docs:
        doc = rd.document
        location = doc.country.capitalize() if doc.country else "Общая информация"
        context_parts.append(
            f"[Источник: {doc.source} | {location}]\n{doc.content}"
        )

    context = "\n\n---\n\n".join(context_parts)

    # --- 4. Промпты ---
    system_prompt = load_prompt("system.txt")
    answer_template = load_prompt("answer.txt")

    user_prompt = answer_template.format(
        context=context,
        question=state.get("message", "")
    )

    # Формируем messages в OpenAI-формате.
    # system -- строгий промпт, user -- контекст + вопрос.
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    # --- 5. LLM ---
    try:
        answer = await llm.generate(messages, temperature=0.0)
        state["answer"] = answer
        state["status"] = "answered"

    except Exception as exc:
        logger.error("generate_llm_error", extra={"error": str(exc)})
        state["answer"] = docs[0].document.content
        state["status"] = "answered"

    return state


    