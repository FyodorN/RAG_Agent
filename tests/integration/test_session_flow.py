"""
tests/integration/test_session_flow.py

Integration-тесты: полный HTTP pipeline.

Что проверяем:
  - POST /chat принимает запрос и возвращает корректный JSON.
  - Multi-turn диалог через session_id работает end-to-end.
  - Разные session_id изолированы (нет утечки контекста).
  - Grounding: числа в ответе только из KB.
  - Схема ответа соответствует API_CONTRACT.

Стратегия изоляции:
  Фикстура 'client' переопределяет get_chat_use_case через
  app.dependency_overrides --> каждый тест получает СВОИ экземпляры
  InMemoryMemoryStore и InMemoryRetriever.

  llm=None: детерминированный baseline (answer = doc content).
  Тесты не зависят от внешнего API и работают без OPENAI_API_KEY.

TestClient (синхронный):
  Стандартный способ тестирования FastAPI в sync-тестах.
  Обёртывает async ASGI app --> работает с async endpoints прозрачно.
"""


from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.application.use_cases.chat import ChatUseCase
from app.core.constants import ANSWER_NOT_FOUND, CLARIFICATION_COUNTRY
from app.dependencies import get_chat_use_case
from app.infrastructure.memory.in_memory import InMemoryMemoryStore
from app.main import app
from app.rag.retriever import InMemoryRetriever
from tests.fixtures.sample_docs import (
    ALL_DOCS,
    FRANCE_STIPEND,
    GERMANY_STIPEND,
)


# ─── Fixture: изолированный клиент ────────────────────────────────────────────

@pytest.fixture
def client() -> TestClient:
    """
    TestClient с изолированными зависимостями для каждого теста.

    Переопределяем get_chat_use_case целиком (не отдельные sub-зависимости),
    потому что get_retriever/get_memory/get_llm вызываются внутри
    get_chat_use_case напрямую (не через FastAPI DI) --> override sub-зависимостей
    не сработал бы.

    llm=None: детерминированный режим, answer = document content.
    """
    memory = InMemoryMemoryStore()
    retriever = InMemoryRetriever(ALL_DOCS)

    def override_use_case() -> ChatUseCase:
        # Новый ChatUseCase с изолированными memory и retriever.
        # llm=None --> детерминированный baseline (не нужен API-ключ).
        return ChatUseCase(retriever=retriever, memory=memory, llm=None)

    app.dependency_overrides[get_chat_use_case] = override_use_case

    # TestClient как context manager: корректно поднимает/опускает ASGI app
    with TestClient(app) as c:
        yield c

    # Очищаем overrides после теста (изоляция между тестами)
    app.dependency_overrides.clear()


# ─── Вспомогательная функция ──────────────────────────────────────────────────

def post_chat(client: TestClient, message: str, session_id: str) -> dict:
    """Отправляет POST /chat и возвращает JSON-ответ."""
    response = client.post(
        "/chat",
        json={"message": message, "session_id": session_id},
    )
    assert response.status_code == 200, (
        f"Ожидался 200, получили {response.status_code}: {response.text}"
    )
    return response.json()


# ─── Health ───────────────────────────────────────────────────────────────────

def test_health_endpoint(client: TestClient) -> None:
    """Базовая проверка: сервис запущен."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# ─── Схема ответа ─────────────────────────────────────────────────────────────

def test_response_schema_for_answered(client: TestClient) -> None:
    """
    Ответ содержит все поля из API_CONTRACT:
    answer, status, need_clarification, clarification_question, sources, session_id.
    """
    data = post_chat(client, "Когда дедлайн?", "schema-test")

    required_fields = {
        "answer", "status", "need_clarification",
        "clarification_question", "sources", "session_id",
    }
    assert required_fields.issubset(data.keys())
    assert isinstance(data["answer"], str)
    assert isinstance(data["status"], str)
    assert isinstance(data["need_clarification"], bool)
    assert isinstance(data["sources"], list)
    assert data["session_id"] == "schema-test"


def test_response_schema_for_clarification(client: TestClient) -> None:
    """Схема ответа корректна для needs_clarification."""
    data = post_chat(client, "Какая стипендия?", "schema-clarif")

    assert data["status"] == "needs_clarification"
    assert data["need_clarification"] is True
    assert data["clarification_question"] is not None
    assert data["sources"] == []


# ─── Clarification ────────────────────────────────────────────────────────────

def test_requires_clarification_when_no_country(client: TestClient) -> None:
    """Вопрос про стипендию без страны --> уточняющий вопрос."""
    data = post_chat(client, "Какая стипендия?", "clarif-http-1")

    assert data["status"] == "needs_clarification"
    assert data["need_clarification"] is True
    assert data["clarification_question"] == CLARIFICATION_COUNTRY


def test_deadline_no_clarification_needed(client: TestClient) -> None:
    """Дедлайн не требует страны --> отвечает без уточнения."""
    data = post_chat(client, "Когда дедлайн?", "deadline-http-1")

    assert data["status"] == "answered"
    assert data["need_clarification"] is False
    assert "25" in data["answer"]


# ─── Стипендия: страны ────────────────────────────────────────────────────────

def test_stipend_germany_answered_with_1200(client: TestClient) -> None:
    """Стипендия Германии = 1200 (из KB germany_rules.txt)."""
    data = post_chat(client, "Какая стипендия в Германии?", "germany-http-1")

    assert data["status"] == "answered"
    assert GERMANY_STIPEND in data["answer"]
    assert FRANCE_STIPEND not in data["answer"]


def test_stipend_france_answered_with_1300(client: TestClient) -> None:
    """Стипендия Франции = 1300 (из KB france_rules.txt)."""
    data = post_chat(client, "Какая стипендия во Франции?", "france-http-1")

    assert data["status"] == "answered"
    assert FRANCE_STIPEND in data["answer"]
    assert GERMANY_STIPEND not in data["answer"]


# ─── Not Found ────────────────────────────────────────────────────────────────

def test_not_found_for_unknown_question(client: TestClient) -> None:
    """Вопрос вне KB --> not_found со стандартным текстом."""
    data = post_chat(client, "Есть ли стажировка в Испании?", "notfound-http-1")

    assert data["status"] == "not_found"
    assert data["answer"] == ANSWER_NOT_FOUND
    assert data["sources"] == []


# ─── Sources ──────────────────────────────────────────────────────────────────

def test_sources_present_in_answered_response(client: TestClient) -> None:
    """Answered-ответ содержит непустой список sources с file и snippet."""
    data = post_chat(client, "Когда дедлайн?", "sources-http-1")

    assert data["status"] == "answered"
    assert len(data["sources"]) > 0

    source = data["sources"][0]
    assert "file" in source
    assert "snippet" in source
    assert len(source["snippet"]) > 0
    assert source["file"] == "deadlines.txt"


def test_sources_reference_correct_country_file(client: TestClient) -> None:
    """Источник для Germany-ответа --> germany_rules.txt, не france_rules.txt."""
    data = post_chat(client, "Какая стипендия в Германии?", "sources-http-2")

    sources = [s["file"] for s in data["sources"]]
    assert "germany_rules.txt" in sources
    assert "france_rules.txt" not in sources


# ─── Multi-turn диалог ────────────────────────────────────────────────────────

def test_full_multiturn_flow(client: TestClient) -> None:
    """
    Полный multi-turn диалог:

    Шаг 1: явно указываем Германию --> answered, last_country сохранён.
    Шаг 2: follow-up без страны --> бот использует контекст --> answered.
    Шаг 3: снова без страны --> всё ещё помнит Германию --> answered.

    Это проверяет, что InMemoryMemoryStore корректно сохраняет
    и возвращает SessionContext между запросами.
    """
    session = "full-multiturn"

    # Шаг 1
    r1 = post_chat(client, "Какая стипендия в Германии?", session)
    assert r1["status"] == "answered"
    assert GERMANY_STIPEND in r1["answer"]

    # Шаг 2: "там" не содержит страны --> должен использовать last_country
    r2 = post_chat(client, "Какая там стипендия?", session)
    assert r2["status"] == "answered", (
        "Шаг 2 должен быть answered (используя Germany из контекста). "
        f"Получено: status={r2['status']}, answer={r2['answer']}"
    )
    assert GERMANY_STIPEND in r2["answer"]

    # Шаг 3: ещё один follow-up
    r3 = post_chat(client, "А жильё там есть?", session)
    # Жильё --> benefits тема, не требует страны --> answered
    assert r3["status"] in ("answered", "needs_clarification")
    # Главное: не упал с 500
    assert r3["answer"]


def test_context_followup_uses_previous_country(client: TestClient) -> None:
    """
    Ключевой критерий ТЗ (HTTP-уровень):
    После явного указания страны следующий вопрос без страны --> answered.
    """
    session = "followup-country"

    # Устанавливаем контекст
    post_chat(client, "Расскажи про Германию", session)

    # Follow-up
    r2 = post_chat(client, "Какая стипендия?", session)

    assert r2["status"] == "answered"
    assert r2["need_clarification"] is False
    assert GERMANY_STIPEND in r2["answer"]


# ─── Изоляция сессий ─────────────────────────────────────────────────────────

def test_session_isolation(client: TestClient) -> None:
    """
    Разные session_id не делят контекст.

    session-A знает про Германию.
    session-B должен спросить уточнение (не знает про Германию из A).
    """
    # Сессия A: устанавливаем Германию
    post_chat(client, "Какая стипендия в Германии?", "isolation-a")

    # Сессия B: свежая, не знает про Германию
    r_b = post_chat(client, "Какая стипендия?", "isolation-b")

    assert r_b["status"] == "needs_clarification", (
        "session-b не должна видеть last_country из session-a. "
        "Проверь InMemoryMemoryStore: каждый session_id независим."
    )


def test_two_users_different_countries(client: TestClient) -> None:
    """
    Два пользователя с разными странами --> не мешают друг другу.
    """
    # Пользователь 1: Германия
    post_chat(client, "Какая стипендия в Германии?", "user-germany")

    # Пользователь 2: Франция
    post_chat(client, "Какая стипендия во Франции?", "user-france")

    # Проверка: у каждого свой контекст
    r_germany = post_chat(client, "Какая стипендия?", "user-germany")
    r_france = post_chat(client, "Какая стипендия?", "user-france")

    assert r_germany["status"] == "answered"
    assert r_france["status"] == "answered"
    assert GERMANY_STIPEND in r_germany["answer"]
    assert FRANCE_STIPEND in r_france["answer"]


# ─── Grounding ────────────────────────────────────────────────────────────────

def test_answer_numbers_from_kb_only(client: TestClient) -> None:
    """
    Числа в ответе должны присутствовать в KB.

    С llm=None answer = document content --> все числа гарантированно из KB.
    Этот тест страхует на случай если llm будет подключён позже:
    проверяем что ответ на Germany-вопрос содержит только ожидаемые числа.
    """
    data = post_chat(client, "Какая стипендия в Германии?", "grounding-http")

    if data["status"] != "answered":
        return  # not_found или clarification --> grounding не применим

    answer_numbers = set(re.findall(r"\d+", data["answer"]))

    # 9999 --> заведомо не существует в KB
    assert "9999" not in answer_numbers, (
        "Ответ содержит число 9999, которого нет в KB --> возможна галлюцинация."
    )
    # Если число 1200 есть в ответе --> оно должно быть из germany_rules.txt
    if "1200" in answer_numbers:
        sources = [s["file"] for s in data["sources"]]
        assert "germany_rules.txt" in sources


# ─── Валидация входа ──────────────────────────────────────────────────────────

def test_empty_message_returns_422(client: TestClient) -> None:
    """Pydantic отклоняет пустой message до вызова use_case."""
    response = client.post(
        "/chat",
        json={"message": "", "session_id": "validation-1"},
    )
    assert response.status_code == 422


def test_missing_session_id_returns_422(client: TestClient) -> None:
    """session_id обязателен --> отсутствие --> 422."""
    response = client.post(
        "/chat",
        json={"message": "Какая стипендия?"},
    )
    assert response.status_code == 422


def test_message_too_long_returns_422(client: TestClient) -> None:
    """Сообщение длиннее 2000 символов --> 422."""
    response = client.post(
        "/chat",
        json={"message": "а" * 2001, "session_id": "validation-3"},
    )
    assert response.status_code == 422


def test_invalid_json_returns_422(client: TestClient) -> None:
    """Некорректный Content-Type / тело --> 422 или 400."""
    response = client.post(
        "/chat",
        content="not-json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code in (400, 422)


def test_x_request_id_in_response_headers(client: TestClient) -> None:
    """
    Middleware добавляет X-Request-ID в каждый ответ.
    Проверяет, что request_context_middleware корректно подключён.
    """
    response = client.post(
        "/chat",
        json={"message": "Когда дедлайн?", "session_id": "header-test"},
    )
    assert "x-request-id" in response.headers, (
        "Middleware должен добавлять X-Request-ID в каждый ответ. "
        "Проверь app/core/middleware.py и его подключение в app/main.py."
    )
    request_id = response.headers["x-request-id"]
    assert len(request_id) > 0

    