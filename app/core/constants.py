"""
app/core/constants.py
Доменные константы детерминированного слоя RAG.

Здесь всё, что определяет, как бот:
  - распознаёт страну в сообщении;
  - классифицирует тему вопроса;
  - решает, нужно ли уточнение страны.

ВАЖНО: значения синхронизированы с metadata документов в knowledge_base.
Добавление новой страны/темы требует изменений и здесь, и в
app/rag/ingestion.py::FILE_METADATA.
"""


from __future__ import annotations

from typing import Final


# --- Страны ---

class Country:
    """Канонические идентификаторы стран (метки в metadata документов)"""

    GERMANY: Final[str] = "germany"
    FRANCE: Final[str] = "france"


SUPPORTED_COUNTRIES: Final[frozenset[str]] = frozenset(
    {Country.GERMANY, Country.FRANCE}
)

# Алиасы для детектора. Сравнение - substring lower-case.
# Префиксы вроде "немецк" покрывают "немецкий", "немецкая", "немецкого" и т.д.
COUNTRY_ALIASES: Final[dict[str, tuple[str, ...]]] = {
    Country.GERMANY: (
        "германия", "германии", "германию", "немецк",
        "берлин", "germany", "german", "berlin", "deutschland",
    ),
    Country.FRANCE: (
        "франция", "франции", "францию", "французск",
        "париж", "france", "french", "paris",
    ),
}


# --- Темы ---

class Topic:
    GENERAL: Final[str] = "general_info"
    DEADLINES: Final[str] = "deadlines"
    BENEFITS: Final[str] = "benefits"
    COUNTRY_RULES: Final[str] = "country_rules"
    UNKNOWN: Final[str] = "unknown"


# Порядок проверки имеет значение: COUNTRY_RULES перекрывает BENEFITS,
# поэтому сначала ищем странозависимые ключевые слова

TOPIC_KEYWORDS: Final[dict[str, tuple[str, ...]]] = {
    Topic.COUNTRY_RULES: (
        "стипенди", "налог", "ставка", "размер выплат",
        "рабочий день", "график", "виза",
        "условия в", "правила в", "требовани",
    ),
    Topic.DEADLINES: (
        "дедлайн", "срок", "когда подать", "когда подача",
        "до какого", "до какой даты", "дата подачи",
        "когда начало", "когда стартует",
    ),
    Topic.BENEFITS: (
        "льгот", "что получ", "что даёт", "что входит",
        "жильё", "жилье", "проезд", "страхов", "сертификат",
        "координатор",
    ),
    Topic.GENERAL: (
        "программ", "стажировк", "этап", "отбор",
        "анкет", "резюме", "язык", "продолжительност",
        "длительност", "формат", "возраст", "кто может",
    ),
}


# Темы, ответ на которые зависит от страны.
# Если topic принадлежит COUNTRY_DEPENDENT_TOPICS и страна не определена ни в текущем
# сообщении, ни в контексте сессии - задаём уточняющий вопрос.
COUNTRY_DEPENDENT_TOPICS: Final[frozenset[str]] = frozenset({Topic.COUNTRY_RULES})


# --- Ответы / шаблоны (соответствуют API_CONTRACT) ---

ANSWER_NOT_FOUND: Final[str] = "В базе знаний нет информации по этому вопросу."

CLARIFICATION_COUNTRY: Final[str] = (
    "Уточните, пожалуйста, локацию: Германия (Берлин) или Франция (Париж)?"
)


# --- Статусы ответа ---

class ChatStatus:
    ANSWERED: Final[str] = "answered"
    NEEDS_CLARIFICATION: Final[str] = "needs_clarification"
    NOT_FOUND: Final[str] = "not_found"