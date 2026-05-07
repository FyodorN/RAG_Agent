"""
app/rag/intent.py

Детерминированный intent detector для MVP.

Задачи:
  - определить страну (country);
  - определить intent-topic (более granular);
  - определить retrieval-topic (совместимый с retriever);
  - понять, требуется ли страна (requires_country);
  - fallback на last_country из SessionContext.

Без использования LLM -- полностью rule-based.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.constants import (
    COUNTRY_ALIASES,
    COUNTRY_DEPENDENT_TOPICS,
    SUPPORTED_COUNTRIES,
    Topic,
)
from app.domain.models.chat import SessionContext


# --- Intent-level topics (более детальные, чем Topic) ---


class IntentTopic:
    STIPEND = "stipend"
    TAX = "tax"
    WORKING_HOURS = "working_hours"
    VISA = "visa"

    DEADLINES = "deadlines"
    BENEFITS = "benefits"
    GENERAL = "general"

    UNKNOWN = "unknown"


# --- keyword rules для intent-level ---


INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    IntentTopic.STIPEND: ("стипенд",),
    IntentTopic.TAX: ("налог",),
    IntentTopic.WORKING_HOURS: ("рабочий день", "график", "часы"),
    IntentTopic.VISA: ("виза",),

    IntentTopic.DEADLINES: ("дедлайн", "срок", "когда подать"),
    IntentTopic.BENEFITS: ("льгот", "жиль", "проезд", "страхов", "сертификат"),
    IntentTopic.GENERAL: ("этап", "отбор", "анкет", "резюме", "язык"),
}


# --- mapping intent -> retrieval topic ---


INTENT_TO_RETRIEVAL: dict[str, str] = {
    IntentTopic.STIPEND: Topic.COUNTRY_RULES,
    IntentTopic.TAX: Topic.COUNTRY_RULES,
    IntentTopic.WORKING_HOURS: Topic.COUNTRY_RULES,
    IntentTopic.VISA: Topic.COUNTRY_RULES,

    IntentTopic.DEADLINES: Topic.DEADLINES,
    IntentTopic.BENEFITS: Topic.BENEFITS,
    IntentTopic.GENERAL: Topic.GENERAL,
}


# --- requires_country ---


INTENT_REQUIRES_COUNTRY: frozenset[str] = frozenset(
    {
        IntentTopic.STIPEND,
        IntentTopic.TAX,
        IntentTopic.WORKING_HOURS,
        IntentTopic.VISA,
    }
)


# --- Result DTO ---


@dataclass(frozen=True)
class IntentResult:
    intent_topic: str
    retrieval_topic: str
    country: str | None
    requires_country: bool


# --- Detector ---


class IntentDetector:
    """Rule-based intent detector"""

    def detect(
        self,
        *,
        message: str,
        session: SessionContext | None = None,
    ) -> IntentResult:
        text = message.lower()

        # 1. detect country from message
        country = self._detect_country(text)

        # 2. detect intent topic
        intent_topic = self._detect_intent_topic(text)

        # 3. map to retrieval topic
        retrieval_topic = INTENT_TO_RETRIEVAL.get(
            intent_topic,
            Topic.UNKNOWN,
        )

        # 4. requires country?
        requires_country = intent_topic in INTENT_REQUIRES_COUNTRY

        # 5. fallback to session.last_country
        if country is None and session and session.last_country:
            country = session.last_country

        return IntentResult(
            intent_topic=intent_topic,
            retrieval_topic=retrieval_topic,
            country=country,
            requires_country=requires_country,
        )

    # --- helpers ---

    def _detect_country(self, text: str) -> str | None:
        for country, aliases in COUNTRY_ALIASES.items():
            for alias in aliases:
                if alias in text:
                    return country
        return None

    def _detect_intent_topic(self, text: str) -> str:
        for topic, keywords in INTENT_KEYWORDS.items():
            for kw in keywords:
                if kw in text:
                    return topic
        return IntentTopic.UNKNOWN

