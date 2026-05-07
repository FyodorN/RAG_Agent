"""
tests/unit/test_intent.py

Unit-тесты для IntentDetector.

Покрывают:
- детекцию страны (включая алиасы)
- классификацию intent-topic
- requires_country логику
- fallback на session.last_country
- edge cases (unknown, mixed language)
"""

import pytest

from app.rag.intent import IntentDetector, IntentTopic
from app.domain.models.chat import SessionContext
from app.core.constants import Country, Topic


@pytest.fixture
def detector() -> IntentDetector:
    return IntentDetector()


# --- COUNTRY DETECTION ---


@pytest.mark.parametrize(
    "message, expected_country",
    [
        ("Какая стипендия в Германии?", Country.GERMANY),
        ("стажировка во Франции", Country.FRANCE),
        ("Berlin stipend", Country.GERMANY),
        ("Paris visa", Country.FRANCE),
        ("Расскажи про немецкую программу", Country.GERMANY),
        ("Французская виза", Country.FRANCE),
        ("Просто вопрос без страны", None),
    ],
)
def test_detect_country(detector, message, expected_country):
    result = detector.detect(message=message)
    assert result.country == expected_country


# --- INTENT TOPIC DETECTION ---


@pytest.mark.parametrize(
    "message, expected_intent",
    [
        ("Какая стипендия?", IntentTopic.STIPEND),
        ("Сколько налог?", IntentTopic.TAX),
        ("Какой рабочий график?", IntentTopic.WORKING_HOURS),
        ("Нужна ли виза?", IntentTopic.VISA),
        ("Когда дедлайн?", IntentTopic.DEADLINES),
        ("Какие льготы?", IntentTopic.BENEFITS),
        ("Как проходит отбор?", IntentTopic.GENERAL),
        ("Что это вообще?", IntentTopic.UNKNOWN),
    ],
)
def test_detect_intent_topic(detector, message, expected_intent):
    result = detector.detect(message=message)
    assert result.intent_topic == expected_intent


# --- RETRIEVAL TOPIC MAPPING ---


@pytest.mark.parametrize(
    "message, expected_topic",
    [
        ("Какая стипендия?", Topic.COUNTRY_RULES),
        ("Сколько налог?", Topic.COUNTRY_RULES),
        ("Рабочий график?", Topic.COUNTRY_RULES),
        ("Нужна ли виза?", Topic.COUNTRY_RULES),
        ("Когда дедлайн?", Topic.DEADLINES),
        ("Какие льготы?", Topic.BENEFITS),
        ("Как проходит отбор?", Topic.GENERAL),
    ],
)
def test_retrieval_topic_mapping(detector, message, expected_topic):
    result = detector.detect(message=message)
    assert result.retrieval_topic == expected_topic


# --- REQUIRES COUNTRY LOGIC ---


@pytest.mark.parametrize(
    "message, expected_requires",
    [
        ("Какая стипендия?", True),
        ("Сколько налог?", True),
        ("Рабочий график?", True),
        ("Нужна ли виза?", True),
        ("Когда дедлайн?", False),
        ("Какие льготы?", False),
    ],
)
def test_requires_country(detector, message, expected_requires):
    result = detector.detect(message=message)
    assert result.requires_country is expected_requires


# --- MVP CRITICAL CASE ---


def test_requires_clarification_when_country_missing(detector):
    result = detector.detect(message="Какая стипендия?")

    assert result.requires_country is True
    assert result.country is None


# --- SESSION FALLBACK ---


def test_session_country_fallback(detector):
    session = SessionContext(
        session_id="test",
        last_country=Country.GERMANY,
    )

    result = detector.detect(
        message="Какая стипендия?",
        session=session,
    )

    assert result.country == Country.GERMANY
    assert result.requires_country is True


def test_session_not_override_explicit_country(detector):
    session = SessionContext(
        session_id="test",
        last_country=Country.GERMANY,
    )

    result = detector.detect(
        message="Какая стипендия во Франции?",
        session=session,
    )

    assert result.country == Country.FRANCE


# --- EDGE CASES ---


def test_unknown_intent(detector):
    result = detector.detect(message="asdfghjkl")

    assert result.intent_topic == IntentTopic.UNKNOWN
    assert result.retrieval_topic == Topic.UNKNOWN


def test_mixed_language_input(detector):
    result = detector.detect(message="stipend в germany")

    assert result.intent_topic == IntentTopic.STIPEND
    assert result.country == Country.GERMANY


def test_empty_message(detector):
    result = detector.detect(message="")

    assert result.intent_topic == IntentTopic.UNKNOWN
    assert result.country is None


# --- ROBUSTNESS ---


@pytest.mark.parametrize(
    "message",
    [
        "СТИПЕНДИЯ В ГЕРМАНИИ",
        "стипендия в германии",
        "Стипендия В Германии",
    ],
)
def test_case_insensitivity(detector, message):
    result = detector.detect(message=message)

    assert result.intent_topic == IntentTopic.STIPEND
    assert result.country == Country.GERMANY

