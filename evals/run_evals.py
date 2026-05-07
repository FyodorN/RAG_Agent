"""
evals/run_evals.py

Eval-runner: прогоняет golden_dataset.yaml через RAG-агент и выводит отчёт.

Запуск:
  python -m evals.run_evals                # стандартный отчёт
  python -m evals.run_evals --verbose      # + детали ответов
  python -m evals.run_evals --fail-fast    # остановиться на первом critical-провале

Exit code:
  0 --> все critical-тесты прошли (MVP-качество подтверждено)
  1 --> есть провальные critical-тесты (MVP-качество НЕ достигнуто)

Архитектура:
  Evals используют use_case напрямую (без HTTP), чтобы:
    - работать без запущенного сервера;
    - не зависеть от OPENAI_API_KEY (llm=None, deterministic baseline);
    - выполняться быстро (нет сетевых задержек).

  Каждый кейс получает уникальный session_id = f"eval__{case.id}",
  поэтому сессии не смешиваются между кейсами даже при общем memory store.

  Для multi-turn кейсов setup_messages прогоняются в той же сессии
  ДО основного запроса --> устанавливая last_country в InMemoryMemoryStore.
"""

from __future__ import annotations

import asyncio
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

# Добавляем корень проекта в sys.path, чтобы импорты app.* работали
# при запуске как 'python -m evals.run_evals' из любой директории.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from app.application.use_cases.chat import ChatUseCase
from app.core.constants import ANSWER_NOT_FOUND
from app.infrastructure.memory.in_memory import InMemoryMemoryStore
from app.rag.ingestion import load_documents
from app.rag.retriever import InMemoryRetriever


# ─── ANSI-цвета ───────────────────────────────────────────────────────────────
# Используем только если вывод идёт в терминал (не в CI pipe без TTY).

_USE_COLOR = sys.stdout.isatty()


def _ansi(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text


def green(t: str) -> str:   return _ansi("32", t)
def red(t: str) -> str:     return _ansi("31;1", t)
def yellow(t: str) -> str:  return _ansi("33", t)
def bold(t: str) -> str:    return _ansi("1", t)
def dim(t: str) -> str:     return _ansi("2", t)
def cyan(t: str) -> str:    return _ansi("36", t)


# ─── Доменные структуры ───────────────────────────────────────────────────────

@dataclass
class EvalCase:
    """
    Один тест-кейс из golden_dataset.yaml.

    Все поля кроме id, category, description, message --> опциональны.
    """
    id: str
    category: str
    description: str
    message: str
    setup_messages: list[str] = field(default_factory=list)
    expected_status: str | None = None
    expected_contains: list[str] = field(default_factory=list)
    expected_not_contains: list[str] = field(default_factory=list)
    expected_sources: list[str] = field(default_factory=list)
    critical: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EvalCase":
        """
        Безопасное создание из dict (YAML-нода).

        Конвертируем все элементы expected_contains в str, потому что YAML
        парсит числа без кавычек как int (1200 → 1200, а не "1200").
        Несмотря на кавычки в нашем YAML, это защита на будущее.
        """
        return cls(
            id=data["id"],
            category=data.get("category", "general"),
            description=data.get("description", ""),
            message=data["message"],
            setup_messages=data.get("setup_messages") or [],
            expected_status=data.get("expected_status"),
            expected_contains=[str(x) for x in (data.get("expected_contains") or [])],
            expected_not_contains=[str(x) for x in (data.get("expected_not_contains") or [])],
            expected_sources=data.get("expected_sources") or [],
            critical=data.get("critical", False),
        )


@dataclass
class EvalResult:
    """Результат прогона одного кейса."""
    case: EvalCase
    passed: bool
    failures: list[str]          # описания нарушений (пусто если passed=True)
    response: dict[str, Any]     # полный ответ use_case (для verbose-режима)
    duration_ms: float


# ─── Проверка ответа ──────────────────────────────────────────────────────────

def check_response(case: EvalCase, response: dict[str, Any]) -> list[str]:
    """
    Сравнивает response с ожиданиями из EvalCase.

    Возвращает список строк-нарушений. Пустой список = PASS.

    Все сравнения case-insensitive (lower()) --> чтобы различия в регистре
    не роняли тест без причины.
    """
    failures: list[str] = []
    answer = response.get("answer", "")
    status = response.get("status", "")
    sources = [s["file"] for s in response.get("sources", [])]

    # 1. Статус ответа
    if case.expected_status and status != case.expected_status:
        failures.append(
            f"status: ожидался '{case.expected_status}', получен '{status}'"
        )

    # 2. Обязательные подстроки в answer
    for substr in case.expected_contains:
        if substr.lower() not in answer.lower():
            short_answer = answer[:100].replace("\n", " ")
            failures.append(
                f"answer не содержит '{substr}' "
                f"(answer: '{short_answer}...')"
            )

    # 3. Запрещённые подстроки в answer
    for substr in case.expected_not_contains:
        if substr.lower() in answer.lower():
            failures.append(
                f"answer НЕ должен содержать '{substr}' (галлюцинация/смешение стран)"
            )

    # 4. Ожидаемые файлы-источники
    for expected_src in case.expected_sources:
        if expected_src not in sources:
            failures.append(
                f"sources не содержит '{expected_src}' (получены: {sources})"
            )

    return failures


# ─── Прогон одного кейса ─────────────────────────────────────────────────────

async def run_case(case: EvalCase, use_case: ChatUseCase) -> EvalResult:
    """
    Выполняет один eval-кейс:
      1. Прогоняет setup_messages (устанавливает last_country для multi-turn).
      2. Выполняет основной message.
      3. Проверяет ответ.

    session_id = f"eval__{case.id}" --> уникален для каждого кейса,
    поэтому сессии кейсов не пересекаются в InMemoryMemoryStore.
    """
    session_id = f"eval__{case.id}"

    # ── Setup: устанавливаем контекст для multi-turn ───────────────────────
    for setup_msg in case.setup_messages:
        # Не проверяем ответы setup-сообщений --> только устанавливаем контекст.
        # Ошибки здесь поглощаются: если setup упал, основной запрос тоже упадёт.
        try:
            await use_case.execute(message=setup_msg, session_id=session_id)
        except Exception:
            pass

    # ── Основной запрос ───────────────────────────────────────────────────
    t0 = time.perf_counter()
    try:
        response = await use_case.execute(
            message=case.message,
            session_id=session_id,
        )
        duration_ms = (time.perf_counter() - t0) * 1000
        failures = check_response(case, response)

    except Exception as exc:
        # Неожиданное исключение = провал кейса
        duration_ms = (time.perf_counter() - t0) * 1000
        return EvalResult(
            case=case,
            passed=False,
            failures=[f"EXCEPTION: {type(exc).__name__}: {exc}"],
            response={},
            duration_ms=duration_ms,
        )

    return EvalResult(
        case=case,
        passed=len(failures) == 0,
        failures=failures,
        response=response,
        duration_ms=duration_ms,
    )


# ─── ASCII progress bar ───────────────────────────────────────────────────────

def _bar(pct: float, width: int = 20) -> str:
    """Рисует ASCII progress bar: [████████████░░░░░░░░] 60%"""
    filled = int(width * pct / 100)
    return "[" + "█" * filled + "░" * (width - filled) + "]"


# ─── Главная функция ─────────────────────────────────────────────────────────

async def run_all(
    dataset_path: Path,
    *,
    verbose: bool = False,
    fail_fast: bool = False,
) -> int:
    """
    Загружает dataset, прогоняет все кейсы, выводит отчёт.

    Args:
        dataset_path: путь к golden_dataset.yaml
        verbose:      показывать ответы бота даже для PASS-кейсов
        fail_fast:    остановиться после первого critical-провала

    Returns:
        0 --> все critical прошли (MVP-качество OK)
        1 --> есть critical-провалы (MVP-качество НЕ достигнуто)
    """

    # ── Загрузка датасета ─────────────────────────────────────────────────
    with open(dataset_path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    if not raw:
        print(red("  Dataset пустой или не валидный YAML."))
        return 1

    cases = [EvalCase.from_dict(c) for c in raw]
    total = len(cases)
    critical_total = sum(1 for c in cases if c.critical)

    print(bold(f"\n{'═' * 65}"))
    print(bold("  RAG Chatbot --> Eval Runner"))
    print(bold(f"  Dataset : {dataset_path.name}"))
    print(bold(f"  Кейсов  : {total} всего  |  {critical_total} critical"))
    print(bold(f"  Режим   : deterministic baseline (llm=None)"))
    print(bold(f"{'═' * 65}\n"))

    # ── Инициализация системы ─────────────────────────────────────────────
    print(dim("  Загрузка Knowledge Base..."))
    try:
        docs = load_documents()
    except Exception as exc:
        print(red(f"\n  ОШИБКА загрузки KB: {exc}"))
        print(red("  Убедитесь что knowledge_base/raw/*.txt доступны и KNOWLEDGE_BASE_DIR настроен."))
        return 1

    retriever = InMemoryRetriever(docs)

    # Один memory store на весь прогон.
    # Изоляция обеспечивается уникальными session_id = f"eval__{case.id}".
    memory = InMemoryMemoryStore()

    # llm=None: детерминированный режим --> answer = docs[0].content.
    # Это гарантирует воспроизводимость без API-ключа и сетевых задержек.
    use_case = ChatUseCase(retriever=retriever, memory=memory, llm=None)

    print(dim(f"  KB загружена: {len(docs)} документов"))
    print(dim("  LLM: baseline (детерминированный, без API-ключа)\n"))

    # ── Прогон кейсов ─────────────────────────────────────────────────────
    results: list[EvalResult] = []

    # Ширина поля id для выравнивания вывода
    max_id_len = max(len(c.id) for c in cases)

    for case in cases:
        result = await run_case(case, use_case)
        results.append(result)

        # ── Inline progress ───────────────────────────────────────────────
        marker = green("✓ PASS") if result.passed else red("✗ FAIL")
        crit_mark = yellow(" [CRITICAL]") if case.critical and not result.passed else ""
        cat_str = dim(f"[{case.category:12s}]")

        print(f"  {marker}  {cat_str}  {case.id:{max_id_len}s}{crit_mark}")

        # Детали провала
        if not result.passed:
            for failure in result.failures:
                print(red(f"           ↳ {failure}"))

        # Verbose: показать ответ бота (даже для PASS)
        if verbose:
            answer_short = result.response.get("answer", "-->")[:80].replace("\n", " ")
            sources = [s["file"] for s in result.response.get("sources", [])]
            print(dim(f"           answer : {answer_short}"))
            print(dim(f"           sources: {sources}"))
            print(dim(f"           latency: {result.duration_ms:.1f}ms"))

        # fail_fast: прерываемся если critical провалился
        if fail_fast and not result.passed and case.critical:
            print(red(f"\n  --fail-fast: остановлено после первого critical-провала.\n"))
            break

    # ── Отчёт по категориям ───────────────────────────────────────────────
    print(bold(f"\n{'─' * 65}"))
    print(bold("  Результаты по категориям:"))
    print(f"{'─' * 65}")

    # Порядок вывода категорий (по смысловой важности)
    category_order = ["clarification", "routing", "general", "not_found", "multi_turn"]
    categories_present = sorted(
        {r.case.category for r in results},
        key=lambda c: category_order.index(c) if c in category_order else 99,
    )

    for cat in categories_present:
        cat_results = [r for r in results if r.case.category == cat]
        passed = sum(1 for r in cat_results if r.passed)
        total_cat = len(cat_results)
        pct = (passed / total_cat * 100) if total_cat else 0.0

        bar = _bar(pct)
        pct_str = f"{passed}/{total_cat} ({pct:.0f}%)"

        if pct == 100.0:
            pct_colored = green(pct_str)
        elif pct >= 75.0:
            pct_colored = yellow(pct_str)
        else:
            pct_colored = red(pct_str)

        print(f"  {cat:14s}  {bar}  {pct_colored}")

    # ── MVP-метрики ───────────────────────────────────────────────────────
    print(bold(f"\n{'─' * 65}"))
    print(bold("  MVP-метрики (требуется 100% по каждой):"))
    print(f"{'─' * 65}")

    # Метрики из плана разработки (Этап 12)
    mvp_checks: list[tuple[str, str]] = [
        ("Clarification accuracy",    "clarification"),
        ("Country routing accuracy",  "routing"),
        ("Not_found correctness",     "not_found"),
        ("General topics accuracy",   "general"),
        ("Multi-turn accuracy",       "multi_turn"),
    ]

    all_mvp_ok = True
    for metric_name, category in mvp_checks:
        cat_results = [r for r in results if r.case.category == category]
        if not cat_results:
            continue

        passed = sum(1 for r in cat_results if r.passed)
        total_cat = len(cat_results)
        pct = passed / total_cat * 100
        is_ok = pct == 100.0

        symbol = green("✓") if is_ok else red("✗")
        pct_colored = green(f"{pct:.0f}%") if is_ok else red(f"{pct:.0f}%")

        print(f"  {symbol}  {metric_name:32s}  {pct_colored}  ({passed}/{total_cat})")

        if not is_ok:
            all_mvp_ok = False

    # ── Итоговая строка ───────────────────────────────────────────────────
    total_passed = sum(1 for r in results if r.passed)
    critical_passed = sum(1 for r in results if r.passed and r.case.critical)
    critical_failed_list = [r for r in results if not r.passed and r.case.critical]
    avg_ms = sum(r.duration_ms for r in results) / len(results) if results else 0.0

    print(bold(f"\n{'═' * 65}"))
    print(bold(
        f"  ИТОГО:   {total_passed}/{total} прошло  |  "
        f"critical: {critical_passed}/{critical_total}  |  "
        f"avg: {avg_ms:.1f}ms"
    ))

    if critical_failed_list:
        print(red(f"\n  ❌ Провалено {len(critical_failed_list)} critical-тестов:"))
        for r in critical_failed_list:
            print(red(f"     • [{r.case.category}] {r.case.id}"))
            for f in r.failures[:2]:  # показываем первые 2 нарушения
                print(red(f"       --> {f}"))
        print(red("\n  MVP-качество НЕ достигнуто. Исправьте провалы и повторите.\n"))
        return 1

    print(green("\n  ✅ Все critical-тесты пройдены. MVP-качество подтверждено.\n"))
    return 0


# ─── Entry point ─────────────────────────────────────────────────────────────

def main() -> None:
    """
    Точка входа для 'python -m evals.run_evals'.

    Флаги:
      --verbose   / -v   : показывать ответы бота для каждого кейса
      --fail-fast / -f   : остановиться на первом critical-провале
    """
    args = sys.argv[1:]
    verbose = "--verbose" in args or "-v" in args
    fail_fast = "--fail-fast" in args or "-f" in args

    dataset_path = Path(__file__).resolve().parent / "golden_dataset.yaml"

    if not dataset_path.exists():
        print(red(f"\n  Файл датасета не найден: {dataset_path}"))
        print(red("  Убедитесь что evals/golden_dataset.yaml существует.\n"))
        sys.exit(1)

    exit_code = asyncio.run(
        run_all(dataset_path, verbose=verbose, fail_fast=fail_fast)
    )
    sys.exit(exit_code)


if __name__ == "__main__":
    main()