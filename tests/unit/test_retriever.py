"""
tests/unit/test_retriever.py

Unit-тесты для InMemoryRetriever.

Что проверяем:
  - Ключевой MVP-критерий: Германия и Франция НЕ смешиваются.
  - Странозависимая тема без страны --> пустой список (не случайный документ).
  - Неизвестная тема --> пустой список.
  - Темы без страны (deadlines, benefits, general) возвращают правильный документ.
  - Token scoring: более релевантный документ получает более высокий score.
  - top_k ограничивает количество результатов.

Тесты синхронные: InMemoryRetriever.retrieve() -- sync метод.
"""

from __future__ import annotations

import pytest

from app.core.constants import Country, Topic
from app.rag.retriever import InMemoryRetriever
from tests.fixtures.sample_docs import (
    ALL_DOCS,
    DEADLINES_DOC,
    FRANCE_STIPEND,
    GERMANY_STIPEND,
)


@pytest.fixture
def retriever() -> InMemoryRetriever:
    """Retriever с полным набором KB-документов из фикстур."""
    return InMemoryRetriever(ALL_DOCS)


# ─── Критерии ТЗ: изоляция стран ─────────────────────────────────────────────

def test_germany_query_retrieves_germany_only(retriever: InMemoryRetriever) -> None:
    """
    Запрос по стипендии для Германии должен вернуть ТОЛЬКО germany_rules.txt.
    france_rules.txt не должен попасть в результат.
    """
    docs = retriever.retrieve(
        topic=Topic.COUNTRY_RULES,
        country=Country.GERMANY,
        query="стипендия",
    )

    assert len(docs) == 1
    assert docs[0].document.country == Country.GERMANY
    assert docs[0].document.source == "germany_rules.txt"
    # Явная проверка: france НЕ попал
    sources = [d.document.source for d in docs]
    assert "france_rules.txt" not in sources


def test_france_query_retrieves_france_only(retriever: InMemoryRetriever) -> None:
    """
    Запрос по стипендии для Франции должен вернуть ТОЛЬКО france_rules.txt.
    """
    docs = retriever.retrieve(
        topic=Topic.COUNTRY_RULES,
        country=Country.FRANCE,
        query="стипендия",
    )

    assert len(docs) == 1
    assert docs[0].document.country == Country.FRANCE
    assert docs[0].document.source == "france_rules.txt"
    sources = [d.document.source for d in docs]
    assert "germany_rules.txt" not in sources


def test_no_country_for_country_dependent_topic_returns_empty(
    retriever: InMemoryRetriever,
) -> None:
    """
    MVP-критерий: если тема зависит от страны, но страна не указана -->
    retriever возвращает [] (не выбирает Германию или Францию случайно).

    Уточняющий вопрос задаётся нодой check_ambiguity РАНЬШЕ, чем вызывается
    retriever. Но retriever тоже защищается сам -- двойная страховка.
    """
    docs = retriever.retrieve(
        topic=Topic.COUNTRY_RULES,
        country=None,
        query="какая стипендия",
    )

    assert docs == [], (
        "Retriever должен вернуть [] при country=None для country_rules. "
        "Нельзя выбирать страну случайно"
    )


# ─── Темы без привязки к стране ───────────────────────────────────────────────

def test_deadlines_returns_correct_doc(retriever: InMemoryRetriever) -> None:
    """Запрос по дедлайнам не требует страны и возвращает deadlines.txt"""
    docs = retriever.retrieve(
        topic=Topic.DEADLINES,
        country=None,
        query="когда дедлайн",
    )

    assert len(docs) == 1
    assert docs[0].document.source == "deadlines.txt"
    # Дата из KB присутствует в контенте
    assert "25" in docs[0].document.content


def test_benefits_returns_correct_doc(retriever: InMemoryRetriever) -> None:
    """Запрос по льготам не требует страны"""
    docs = retriever.retrieve(
        topic=Topic.BENEFITS,
        country=None,
        query="какие льготы",
    )

    assert len(docs) == 1
    assert docs[0].document.source == "benefits.txt"


def test_general_returns_correct_doc(retriever: InMemoryRetriever) -> None:
    """Запрос по общей информации не требует страны"""
    docs = retriever.retrieve(
        topic=Topic.GENERAL,
        country=None,
        query="программа стажировки",
    )

    assert len(docs) == 1
    assert docs[0].document.source == "general_info.txt"


# ─── Неизвестная тема ─────────────────────────────────────────────────────────

def test_unknown_topic_returns_empty(retriever: InMemoryRetriever) -> None:
    """
    Тема 'unknown' не соответствует ни одному документу --> пустой список.
    Это корректное поведение для вопросов вне базы знаний
    """
    docs = retriever.retrieve(
        topic=Topic.UNKNOWN,
        country=None,
        query="что-нибудь непонятное",
    )

    assert docs == []


def test_unknown_topic_with_country_still_returns_empty(
    retriever: InMemoryRetriever,
) -> None:
    """Даже с указанием страны unknown-тема возвращает []"""
    docs = retriever.retrieve(
        topic=Topic.UNKNOWN,
        country=Country.GERMANY,
        query="стажировка в Испании",
    )

    assert docs == []


# ─── Token scoring ────────────────────────────────────────────────────────────

def test_token_scoring_higher_overlap_wins(retriever: InMemoryRetriever) -> None:
    """
    Документ с большим пересечением токенов с запросом получает более высокий score.

    Используем два документа одной темы: DEADLINES содержит слово "дедлайн",
    BENEFITS -- нет. Но у нас только по одному документу на тему, поэтому
    проверяем что score > 1.0 при наличии overlap (базовый score = 1.0).
    """
    docs = retriever.retrieve(
        topic=Topic.DEADLINES,
        country=None,
        query="дедлайн апреля подача",  # совпадают с токенами в deadlines.txt
    )

    assert len(docs) == 1
    # score = 1.0 (base) + overlap_count ≥ 1.0
    assert docs[0].score >= 1.0
    # При overlap с "дедлайн" score должен быть > 1.0
    assert docs[0].score > 1.0


def test_score_base_when_no_overlap(retriever: InMemoryRetriever) -> None:
    """
    Даже без overlap токенов документ возвращается со score=1.0 (base).
    Это гарантирует, что короткие запросы ("когда?") тоже получают результат
    """
    docs = retriever.retrieve(
        topic=Topic.DEADLINES,
        country=None,
        query="xyz",  # нет общих токенов с deadlines.txt
    )

    assert len(docs) == 1
    assert docs[0].score == 1.0  # только base score


# ─── top_k ────────────────────────────────────────────────────────────────────

def test_top_k_limits_results(retriever: InMemoryRetriever) -> None:
    """
    top_k=1 возвращает максимум 1 документ.
    Важно для контроля размера контекста, передаваемого в LLM.
    """
    docs = retriever.retrieve(
        topic=Topic.DEADLINES,
        country=None,
        query="дедлайн",
        top_k=1,
    )

    assert len(docs) <= 1


# ─── Инициализация ────────────────────────────────────────────────────────────

def test_retriever_requires_at_least_one_document() -> None:
    """InMemoryRetriever не принимает пустой список документов"""
    with pytest.raises(ValueError, match="at least one document"):
        InMemoryRetriever([])


def test_germany_answer_contains_correct_stipend(retriever: InMemoryRetriever) -> None:
    """Документ для Германии содержит стипендию 1200 (не 1300)"""
    docs = retriever.retrieve(
        topic=Topic.COUNTRY_RULES,
        country=Country.GERMANY,
        query="стипендия",
    )

    assert len(docs) == 1
    assert GERMANY_STIPEND in docs[0].document.content
    assert FRANCE_STIPEND not in docs[0].document.content


def test_france_answer_contains_correct_stipend(retriever: InMemoryRetriever) -> None:
    """Документ для Франции содержит стипендию 1300 (не 1200)"""
    docs = retriever.retrieve(
        topic=Topic.COUNTRY_RULES,
        country=Country.FRANCE,
        query="стипендия",
    )

    assert len(docs) == 1
    assert FRANCE_STIPEND in docs[0].document.content
    assert GERMANY_STIPEND not in docs[0].document.content

