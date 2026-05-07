"""
tests/unit/test_graph.py

Unit-тесты для LangGraph агента (полный граф, без HTTP).

Стратегия тестирования:
  - llm=None (детерминированный baseline): answer = docs[0].document.content.
    Позволяет точно проверить routing и content без зависимости от LLM.
  - Кастомные LLM-заглушки: тестируют grounding-валидацию и защиту от LLM-вызова.
  - Каждый тест получает свежие graph/memory/retriever (function-scope fixtures).

asyncio_mode = "auto" в pyproject.toml:
  async def test_...() запускается как asyncio-тест автоматически,
  без декоратора @pytest.mark.asyncio.
"""

from __future__ import annotations

import pytest

from app.agent.graph import build_graph
from app.core.constants import ANSWER_NOT_FOUND, CLARIFICATION_COUNTRY, Country
from app.domain.interfaces.llm import LLMProvider
from app.infrastructure.memory.in_memory import InMemoryMemoryStore
from app.rag.retriever import InMemoryRetriever
from tests.fixtures.sample_docs import ALL_DOCS, FRANCE_STIPEND, GERMANY_STIPEND


# ─── Вспомогательные LLM-заглушки ────────────────────────────────────────────

class MustNotCallLLM:
    """
    LLM-заглушка, которая РОНЯЕТ тест если её вызвали.

    Используется чтобы доказать: при clarification-ветке граф НЕ вызывает LLM.
    Если нода generate вызовет llm.generate() --> тест упадёт с явным сообщением.
    """

    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> str:
        pytest.fail(
            "LLM.generate() не должен вызываться при clarification или not_found ветке. "
            "Проверь логику графа: generate node должна пропускать LLM при пустых docs."
        )
        return ""  # unreachable, для type-checker


class HallucinatingLLM:
    """
    LLM-заглушка, возвращающая число, которого НЕТ в базе знаний.

    Используется для тестирования validate_grounding:
      9999 отсутствует во всех KB-документах -->
      validate_grounding должна заменить ответ на ANSWER_NOT_FOUND.
    """

    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> str:
        return "Стипендия составляет 9999 евро в месяц."


# ─── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
def retriever() -> InMemoryRetriever:
    """Свежий retriever для каждого теста (function scope)."""
    return InMemoryRetriever(ALL_DOCS)


@pytest.fixture
def memory() -> InMemoryMemoryStore:
    """
    Свежий in-memory store для каждого теста.
    Гарантирует изоляцию: last_country не переносится между тестами.
    """
    return InMemoryMemoryStore()


async def _invoke(graph, message: str, session_id: str) -> dict:
    """
    Вспомогательная функция: вызывает граф и возвращает response dict.

    config["configurable"]["thread_id"] --> обязательный параметр LangGraph
    при компиляции с MemorySaver checkpointer.
    """
    result = await graph.ainvoke(
        {"message": message, "session_id": session_id},
        config={"configurable": {"thread_id": session_id}},
    )
    return result["response"]


# ─── Clarification ────────────────────────────────────────────────────────────

async def test_clarification_when_no_country(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """
    MVP-критерий: вопрос без страны по странозависимой теме -->
    бот НЕ выбирает случайную страну, а задаёт уточняющий вопрос.
    """
    graph = build_graph(retriever, memory, llm=None)
    response = await _invoke(graph, "Какая стипендия?", "clarif-1")

    assert response["status"] == "needs_clarification"
    assert response["need_clarification"] is True
    assert response["clarification_question"] == CLARIFICATION_COUNTRY
    assert response["sources"] == []


async def test_no_llm_call_when_clarification_needed(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """
    При clarification граф должен вернуть ответ без обращения к LLM.

    MustNotCallLLM роняет тест если llm.generate() будет вызван.
    Это проверяет, что conditional edge check_ambiguity --> format
    работает корректно и минует ноды retrieve и generate.
    """
    graph = build_graph(retriever, memory, llm=MustNotCallLLM())
    response = await _invoke(graph, "Какая стипендия?", "no-llm-1")

    assert response["status"] == "needs_clarification"
    # Если дошли сюда --> LLM не был вызван ✓


async def test_clarification_for_tax_without_country(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """Налог --> страно-зависимая тема, без страны --> уточнение."""
    graph = build_graph(retriever, memory, llm=None)
    response = await _invoke(graph, "Сколько налог?", "clarif-tax")

    assert response["status"] == "needs_clarification"
    assert response["need_clarification"] is True


# ─── Стипендия: Германия ──────────────────────────────────────────────────────

async def test_stipend_with_germany_answers_1200(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """
    Ключевой критерий ТЗ: запрос про Германию --> ответ содержит 1200.

    llm=None: answer = germany_rules.txt content (детерминировано).
    validate_grounding: 1200 есть в контексте --> не блокирует.
    """
    graph = build_graph(retriever, memory, llm=None)
    response = await _invoke(graph, "Какая стипендия в Германии?", "germany-1")

    assert response["status"] == "answered"
    assert response["need_clarification"] is False
    assert GERMANY_STIPEND in response["answer"]       # "1200"
    assert FRANCE_STIPEND not in response["answer"]    # "1300" не должна быть
    # Источник указан корректно
    sources = [s["file"] for s in response["sources"]]
    assert "germany_rules.txt" in sources
    assert "france_rules.txt" not in sources


# ─── Стипендия: Франция ───────────────────────────────────────────────────────

async def test_stipend_with_france_answers_1300(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """
    Ключевой критерий ТЗ: запрос про Францию --> ответ содержит 1300.

    Страны не смешиваются: 1200 (Германия) отсутствует в ответе.
    """
    graph = build_graph(retriever, memory, llm=None)
    response = await _invoke(graph, "Какая стипендия во Франции?", "france-1")

    assert response["status"] == "answered"
    assert FRANCE_STIPEND in response["answer"]        # "1300"
    assert GERMANY_STIPEND not in response["answer"]   # "1200" не должна быть
    sources = [s["file"] for s in response["sources"]]
    assert "france_rules.txt" in sources
    assert "germany_rules.txt" not in sources


# ─── Not Found ────────────────────────────────────────────────────────────────

async def test_not_found_for_unknown_question(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """
    Вопрос вне базы знаний --> not_found, стандартный текст ответа.

    "Есть ли стажировка в Испании?" --> Испания не в COUNTRY_ALIASES,
    тема не распознаётся --> retrieval_topic=unknown --> retriever вернёт [].
    """
    graph = build_graph(retriever, memory, llm=None)
    response = await _invoke(graph, "Есть ли стажировка в Испании?", "notfound-1")

    assert response["status"] == "not_found"
    assert response["answer"] == ANSWER_NOT_FOUND
    assert response["sources"] == []


async def test_not_found_does_not_hallucinate(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """При not_found ответ строго равен ANSWER_NOT_FOUND --> без добавлений."""
    graph = build_graph(retriever, memory, llm=None)
    response = await _invoke(graph, "Какая погода в Берлине?", "notfound-2")

    assert response["status"] == "not_found"
    assert response["answer"] == ANSWER_NOT_FOUND


# ─── Дедлайн (без страны) ────────────────────────────────────────────────────

async def test_deadline_answered_without_country(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """
    Дедлайн --> не страно-зависимая тема.
    Вопрос без страны --> ответ без уточнения.
    """
    graph = build_graph(retriever, memory, llm=None)
    response = await _invoke(graph, "Когда дедлайн?", "deadline-1")

    assert response["status"] == "answered"
    assert response["need_clarification"] is False
    assert "25" in response["answer"]  # "25 апреля"
    sources = [s["file"] for s in response["sources"]]
    assert "deadlines.txt" in sources


# ─── Multi-turn: контекст сессии ─────────────────────────────────────────────

async def test_context_followup_uses_previous_country(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """
    Ключевой критерий ТЗ: multi-turn диалог.

    Шаг 1: явно указываем Германию --> last_country сохраняется в InMemoryMemoryStore.
    Шаг 2: вопрос без страны --> бот восстанавливает страну из сессии --> не спрашивает.

    Оба запроса используют один graph (один MemorySaver) и один memory store.
    """
    graph = build_graph(retriever, memory, llm=None)
    session = "multi-turn-1"

    # Шаг 1: устанавливаем контекст "Германия"
    r1 = await _invoke(graph, "Какая стипендия в Германии?", session)
    assert r1["status"] == "answered"

    # Шаг 2: follow-up без страны --> "там" не содержит страны
    r2 = await _invoke(graph, "Какая там стипендия?", session)

    # Бот должен использовать last_country="germany" из сессии
    assert r2["status"] == "answered", (
        f"Ожидался answered (используя контекст германии), "
        f"получили: {r2['status']}. "
        f"Убедитесь, что update_memory сохраняет last_country."
    )
    assert r2["need_clarification"] is False
    assert GERMANY_STIPEND in r2["answer"]


async def test_session_isolation_between_users(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """
    Разные session_id не делят контекст.

    session-A знает про Германию --> session-B не должен наследовать.
    """
    graph = build_graph(retriever, memory, llm=None)

    # Пользователь A: устанавливает Германию
    await _invoke(graph, "Какая стипендия в Германии?", "session-a")

    # Пользователь B: спрашивает без страны в своей сессии
    r_b = await _invoke(graph, "Какая стипендия?", "session-b")

    # Сессия B не должна знать про Германию из сессии A
    assert r_b["status"] == "needs_clarification", (
        "session-b не должна видеть last_country из session-a. "
        "Проверь: InMemoryMemoryStore использует разные ключи для разных session_id."
    )


async def test_country_updates_in_multiturn(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """
    Смена страны в диалоге: сначала Германия, потом Франция.
    Второй ответ должен быть про Францию (1300), не про Германию (1200).
    """
    graph = build_graph(retriever, memory, llm=None)
    session = "country-switch"

    # Шаг 1: Германия
    await _invoke(graph, "Какая стипендия в Германии?", session)

    # Шаг 2: явно Франция --> должна перезаписать last_country
    r2 = await _invoke(graph, "А какая стипендия во Франции?", session)

    assert r2["status"] == "answered"
    assert FRANCE_STIPEND in r2["answer"]
    assert GERMANY_STIPEND not in r2["answer"]


# ─── Grounding validation ─────────────────────────────────────────────────────

async def test_answer_does_not_include_unseen_numbers(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """
    Ключевой критерий ТЗ: validate_grounding отсекает галлюцинации.

    HallucinatingLLM возвращает "9999 евро" --> числа нет в germany_rules.txt.
    validate_grounding обнаруживает: 9999 ∉ context_numbers -->
    заменяет ответ на ANSWER_NOT_FOUND.

    Это защищает от случая, когда LLM "вспоминает" число из обучающих данных
    вместо того чтобы использовать переданный контекст.
    """
    graph = build_graph(retriever, memory, llm=HallucinatingLLM())
    response = await _invoke(graph, "Какая стипендия в Германии?", "grounding-1")

    # validate_grounding должна отклонить ответ с галлюцинированным числом
    assert response["status"] == "not_found", (
        "validate_grounding должна заменить ответ с 9999 (не из KB) "
        "на ANSWER_NOT_FOUND."
    )
    assert "9999" not in response["answer"]
    assert response["answer"] == ANSWER_NOT_FOUND


async def test_grounding_passes_for_correct_numbers(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """
    validate_grounding НЕ блокирует ответ, если числа из контекста.

    llm=None: answer = germany_rules.txt content (только числа из KB).
    Grounding должна пропустить такой ответ (status остаётся answered).
    """
    graph = build_graph(retriever, memory, llm=None)
    response = await _invoke(graph, "Какая стипендия в Германии?", "grounding-2")

    # 1200 есть в контексте --> grounding не блокирует
    assert response["status"] == "answered"
    assert GERMANY_STIPEND in response["answer"]


# ─── Sources ──────────────────────────────────────────────────────────────────

async def test_sources_returned_for_answered(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """Для answered-ответа sources содержат имя файла и snippet."""
    graph = build_graph(retriever, memory, llm=None)
    response = await _invoke(graph, "Когда дедлайн?", "sources-1")

    assert response["status"] == "answered"
    assert len(response["sources"]) > 0

    source = response["sources"][0]
    assert "file" in source
    assert "snippet" in source
    assert source["file"] == "deadlines.txt"
    assert len(source["snippet"]) > 0


async def test_sources_empty_for_clarification(
    retriever: InMemoryRetriever,
    memory: InMemoryMemoryStore,
) -> None:
    """При clarification sources должен быть пустым списком."""
    graph = build_graph(retriever, memory, llm=None)
    response = await _invoke(graph, "Какая стипендия?", "sources-2")

    assert response["status"] == "needs_clarification"
    assert response["sources"] == []

    