"""
tests/integration/test_chat_api.py

запуск:
pytest tests/integration/test_chat_api.py -v

Integration тесты для /chat endpoint.

Проверяют:
- полный pipeline HTTP ->  API -> UseCase -> Graph -> Intent -> Memory -> Retriever -> Response
- multi-turn контекст через session_id
- ветвления: clarification (нет страны) / answered (контекст работает) / not_found
"""


import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


# =========================
# 1. Clarification
# =========================

def test_requires_clarification_when_country_missing(client: TestClient):
    response = client.post(
        "/chat",
        json={
            "session_id": "clarification-test",
            "message": "Какая стипендия?",
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "needs_clarification"
    assert data["need_clarification"] is True
    assert data["clarification_question"] is not None


# =========================
# 2. Multi-turn context
# =========================

def test_multi_turn_country_context(client: TestClient):
    session_id = "multi-turn-test"

    # Шаг 1: задаём страну
    r1 = client.post(
        "/chat",
        json={
            "session_id": session_id,
            "message": "Расскажи про Германию",
        },
    )

    assert r1.status_code == 200

    # Шаг 2: используем "там"
    r2 = client.post(
        "/chat",
        json={
            "session_id": session_id,
            "message": "Какая там стипендия?",
        },
    )
    # "там" -> last_country
    # если это сломается - тест сразу упадёт

    assert r2.status_code == 200
    data = r2.json()

    assert data["status"] == "answered"
    assert data["need_clarification"] is False
    assert "стипенд" in data["answer"].lower()


# =========================
# 3. Session isolation

# Проверяет изоляцию пользователей
# =========================

def test_session_isolation(client: TestClient):
    # session A
    client.post(
        "/chat",
        json={
            "session_id": "session-a",
            "message": "Расскажи про Германию",
        },
    )

    # session B - не знает страну
    r = client.post(
        "/chat",
        json={
            "session_id": "session-b",
            "message": "Какая там стипендия?",
        },
    )

    data = r.json()

    assert data["status"] == "needs_clarification"


# =========================
# 4. Not found
# =========================

def test_not_found_response(client: TestClient):
    response = client.post(
        "/chat",
        json={
            "session_id": "not-found-test",
            "message": "Есть ли стажировка в Испании?",
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "not_found"
    assert data["answer"] == "В базе знаний нет информации по этому вопросу."


"""
=========================
    5. Deadlines (no country required)

Проверяет ветвления graph
clarification
answered
not_found

покрывает весь workflow
=========================
"""

def test_deadline_without_country(client: TestClient):
    response = client.post(
        "/chat",
        json={
            "session_id": "deadline-test",
            "message": "Когда дедлайн?",
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "answered"
    assert data["need_clarification"] is False


# =========================
# 6. Sources returned
# =========================

def test_sources_present_in_answer(client: TestClient):
    response = client.post(
        "/chat",
        json={
            "session_id": "sources-test",
            "message": "Когда дедлайн?",
        },
    )

    data = response.json()

    assert isinstance(data["sources"], list)
    assert len(data["sources"]) > 0

    source = data["sources"][0]
    assert "file" in source
    assert "snippet" in source


"""
Частые проблемы (если тест упадёт)

1. always needs_clarification
- memory не работает
- проверить: memory node в graph

2 session leakage
- memory singleton не работает
- проверить @lru_cache

3. not_found не срабатывает
- retriever возвращает docs без фильтра

4. sources пустые
- format_response не добавляет docs

"""