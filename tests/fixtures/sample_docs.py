"""
tests/fixtures/sample_docs.py

Минимальный набор Document-объектов для unit-тестов.

Зачем нужны фикстуры, а не чтение с диска?
  - Тесты не зависят от файловой системы и рабочей директории.
  - Контент зафиксирован: тест проверяет поведение, а не содержимое файла.
  - Быстрее: нет I/O.
  - Содержимое соответствует реальным KB-файлам (knowledge_base/raw/).

Константы GERMANY_STIPEND / FRANCE_STIPEND используются в тестах явно
чтобы тест читался как спецификация:
  assert GERMANY_STIPEND in response["answer"]
"""


from __future__ import annotations

from app.core.constants import Country, Topic
from app.domain.models.document import Document

# ─── Числа из KB (для grounding-тестов) ──────────────────────────────────────
GERMANY_STIPEND = "1200"   # germany_rules.txt
FRANCE_STIPEND = "1300"    # france_rules.txt
DEADLINE_DATE = "25"       # "25 апреля" в deadlines.txt

# ─── Документы (точный контент из ТЗ) ────────────────────────────────────────

GERMANY_DOC = Document(
    source="germany_rules.txt",
    topic=Topic.COUNTRY_RULES,
    country=Country.GERMANY,
    city="berlin",
    content=(
        "Правила для локации: Германия (Берлин).\n"
        "Ставка стипендии: 1200 евро в месяц.\n"
        "Налог на стипендию: 15%.\n"
        "Рабочий день: с 9:00 до 18:00.\n"
        "Требуется виза типа D для пребывания свыше 90 дней."
    ),
)

FRANCE_DOC = Document(
    source="france_rules.txt",
    topic=Topic.COUNTRY_RULES,
    country=Country.FRANCE,
    city="paris",
    content=(
        "Правила для локации: Франция (Париж).\n"
        "Ставка стипендии: 1300 евро в месяц.\n"
        "Налог на стипендию: 20%.\n"
        "Рабочий день: с 10:00 до 19:00.\n"
        "Требуется виза типа VLS-TS для пребывания свыше 90 дней."
    ),
)

DEADLINES_DOC = Document(
    source="deadlines.txt",
    topic=Topic.DEADLINES,
    country=None,
    city=None,
    content=(
        "Прием заявок на летнюю стажировку открывается 1 апреля.\n"
        "Дедлайн подачи документов — 25 апреля.\n"
        "Результаты отбора публикуются 1 мая.\n"
        "Начало стажировки — 1 июня."
    ),
)

BENEFITS_DOC = Document(
    source="benefits.txt",
    topic=Topic.BENEFITS,
    country=None,
    city=None,
    content=(
        "Стажерам предоставляется жилье в кампусе.\n"
        "Оплачивается проезд до места стажировки.\n"
        "Выдается страховка на весь период.\n"
        "По окончании выдается сертификат."
    ),
)

GENERAL_DOC = Document(
    source="general_info.txt",
    topic=Topic.GENERAL,
    country=None,
    city=None,
    content=(
        'Программа международной стажировки "CdekStart" открыта для студентов последних курсов.\n'
        "Для участия необходимо заполнить анкету на сайте и приложить резюме.\n"
        "Отбор проходит в два этапа: тестирование и собеседование.\n"
        "Язык общения в программе — английский."
    ),
)

# ─── Полный набор (соответствует knowledge_base/raw/) ─────────────────────────
ALL_DOCS = [GERMANY_DOC, FRANCE_DOC, DEADLINES_DOC, BENEFITS_DOC, GENERAL_DOC]

