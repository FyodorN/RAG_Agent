# RAG Chatbot -- FastAPI + LangGraph

> MVP RAG-агент для консультаций по программе международной стажировки **CdekStart**.
>
> Отвечает строго по базе знаний, не галлюцинирует, поддерживает диалоговый контекст.

---

## Содержание

- [Что делает сервис](#что-делает-сервис)
- [Ключевые особенности](#ключевые-особенности)
- [Архитектура](#архитектура)
- [Структура проекта](#структура-проекта)
- [Быстрый старт](#быстрый-старт)
- [API Reference](#api-reference)
- [Демо-сценарии](#демо-сценарии)
- [Конфигурация LLM](#конфигурация-llm)
- [Тесты](#тесты)
- [Eval-набор (оценка качества)](#eval-набор-оценка-качества)
- [База знаний](#база-знаний)
- [Ключевые решения](#ключевые-решения)
- [Ограничения MVP](#ограничения-mvp)
- [Устранение проблем](#устранение-проблем)
- [Дальнейшее развитие](#дальнейшее-развитие)

---

## Что делает сервис

Сервис принимает текстовый вопрос пользователя и отвечает **строго на основе 5 документов базы знаний** программы стажировки.

**Главный кейс:** документы по Германии и Франции намеренно похожи по структуре, но содержат разные данные (стипендия, налог, виза). Бот должен **не смешивать** их и задавать уточняющий вопрос, если страна не указана.

| Запрос | Поведение |
|---|---|
| `"Какая стипендия?"` | ❓ Спрашивает страну |
| `"Какая стипендия в Германии?"` | ✅ Отвечает: 1200 €/мес |
| `"Какая стипендия во Франции?"` | ✅ Отвечает: 1300 €/мес |
| `"Когда дедлайн?"` | ✅ Отвечает без уточнения |
| `"Стажировка в Испании?"` | ℹ️ Нет информации в KB |
| `"Германия" --> "А стипендия?"` | ✅ Помнит контекст, отвечает про Германию |

---

## Ключевые особенности

- **Детерминированный routing** -- страна и тема определяются без LLM (rule-based), LLM вызывается только для генерации ответа. Надёжнее и дешевле.

- **Двойная защита от смешения данных** -- intent detector + retriever фильтруют по metadata (`country=germany/france`), а не по семантическому поиску.

- **Grounding validation** -- числа в ответе LLM проверяются против retrieved-контекста. Галлюцинированное число --> ответ заменяется на "нет информации".

- **Multi-turn контекст** -- `last_country` сохраняется в сессии. Работает без повторного указания страны.

- **LLM-агностичность** -- провайдер меняется через `.env` без изменения кода. Работает с OpenAI, любым OpenAI-compatible API (vLLM, Ollama, LM Studio) и тестовым fake-режимом.

---

## Архитектура

```text
Client
 │
 ▼
POST /chat (FastAPI)          <-- валидация, security, HTTP-контракт
 │
 ▼
ChatUseCase                   <-- оркестрация, вызов графа
 │
 ▼
LangGraph Agent (StateGraph)
 │
 ├── load_context            <-- загрузить SessionContext (last_country)
 ├── detect_intent           <-- rule-based: страна + тема + requires_country
 ├── update_memory           <-- сохранить last_country в сессию
 ├── check_ambiguity ──────────── requires_country=True AND country=None
 │       │                                │
 │   [continue]                    [clarification]
 │       │                                │
 ├── retrieve_documents             format_response
 ├── generate_answer                      │
 │       │                              END
 │   [not_found]
 │       │
 │   format_response
 │       │
 ├── validate_grounding       <-- числовая проверка: нет галлюцинаций
 └── format_response ──────────────────────────────────────────── END
```

**Слои приложения:**

```text
app/
├── api/           HTTP: Pydantic-схемы, endpoint, exception mapping
├── application/   Use-case: оркестрация одного запроса
├── agent/         LangGraph: граф, ноды, state, промпты
├── rag/           Retrieval: intent detection, ingestion, retriever
├── domain/        Контракты (Protocol) и доменные модели
├── infrastructure/ Реализации: LLM провайдеры, memory store
└── core/          Logging, exceptions, constants, security, middleware
```

---

## Структура проекта

```text
rag-chatbot/
│
├── app/                          # Production-код
│   ├── main.py                   # FastAPI app factory
│   ├── config.py                 # Pydantic Settings (все env-переменные)
│   ├── dependencies.py           # DI: retriever, memory, llm, use_case
│   │
│   ├── api/
│   │   └── chat.py               # POST /chat endpoint
│   │
│   ├── application/
│   │   └── use_cases/chat.py     # ChatUseCase.execute()
│   │
│   ├── agent/
│   │   ├── graph.py              # build_graph() -- сборка LangGraph
│   │   ├── state.py              # AgentState (TypedDict)
│   │   ├── nodes/                # Ноды: load_context, detect_intent, ...
│   │   └── prompts/              # system.txt, answer.txt, grounding.txt
│   │
│   ├── rag/
│   │   ├── intent.py             # Rule-based intent & country detection
│   │   ├── retriever.py          # InMemoryRetriever (metadata filter + scoring)
│   │   └── ingestion.py          # Загрузка KB из .txt файлов
│   │
│   ├── domain/
│   │   ├── interfaces/           # Protocol: LLMProvider, MemoryStore, Retriever
│   │   └── models/               # Document, RetrievedDocument, SessionContext
│   │
│   ├── infrastructure/
│   │   ├── llm/                  # base, fake, openai, factory
│   │   └── memory/               # InMemoryMemoryStore (async)
│   │
│   └── core/
│       ├── constants.py          # Country, Topic, алиасы, ключевые слова
│       ├── exceptions.py         # AppError, KnowledgeBaseError, ...
│       ├── logging.py            # JSON structured logging
│       ├── middleware.py         # request_id, latency logging
│       └── security.py           # Валидация и санитизация input
│
├── knowledge_base/
│   └── raw/                      # 5 txt-файлов KB (соответствует data/ из ТЗ)
│
├── tests/
│   ├── fixtures/sample_docs.py   # Документы для unit-тестов (без диска)
│   ├── unit/                     # test_retriever.py, test_intent.py, test_graph.py
│   └── integration/              # test_chat_api.py, test_session_flow.py
│
├── evals/
│   ├── golden_dataset.yaml       # 23 эталонных сценария
│   └── run_evals.py              # Eval runner (python -m evals.run_evals)
│
├── .env.example                  # Шаблон конфигурации
├── docker-compose.yml
├── Dockerfile
├── Makefile
└── pyproject.toml
```

> **Примечание:** ТЗ предписывает папку `data/` для базы знаний.
>
> В этом проекте использована более организованная структура `knowledge_base/raw/`,
>
> что соответствует production-практике. Путь настраивается через `KNOWLEDGE_BASE_DIR` в `.env`.

---

## Быстрый старт

### Требования

- Docker + Docker Compose
- (опционально) Python 3.12+ для локального запуска

### 1. Клонировать и настроить

```bash
git clone <repo_url>
cd rag-chatbot

# Скопировать шаблон конфигурации
cp .env.example .env
```

По умолчанию `.env` содержит `LLM_PROVIDER=fake` -- сервис запустится **без API-ключа**, отвечая контентом документов напрямую.

Чтобы использовать реальный LLM -- указать в `.env`:

```dotenv
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
```

### 2. Запустить

```bash
docker-compose up --build
```

Сервис доступен на `http://localhost:8000`.

### 3. Проверить

```bash
curl http://localhost:8000/health
# {"status": "ok"}
```

### Локальный запуск (без Docker)

```bash
pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## API Reference

### `POST /chat`

**Content-Type:** `application/json`

#### Request

```json
{
  "message": "Какая стипендия в Германии?",
  "session_id": "user-123"
}
```

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `message` | string | 1–2000 символов | Вопрос пользователя |
| `session_id` | string | 1–100 символов | ID сессии диалога (любая строка) |

> `session_id` -- ключ для multi-turn контекста. Используй одинаковый ID в пределах одного разговора. Разные пользователи должны иметь разные ID.

#### Response

```json
{
  "answer": "string",
  "status": "answered | needs_clarification | not_found",
  "need_clarification": false,
  "clarification_question": "string | null",
  "sources": [
    {"file": "germany_rules.txt", "snippet": "Правила для локации..."}
  ],
  "session_id": "user-123"
}
```

| `status` | Когда | `answer` содержит |
|---|---|---|
| `answered` | Найден документ, сгенерирован ответ | Ответ по теме |
| `needs_clarification` | Тема зависит от страны, страна не указана | Текст уточняющего вопроса |
| `not_found` | Тема не распознана или не в KB | "В базе знаний нет информации по этому вопросу." |

#### HTTP-коды ошибок

| Код | Причина |
|---|---|
| `422` | Невалидный запрос (пустой message, отсутствует session_id, message > 2000 символов) |
| `500` | Внутренняя ошибка сервера |
| `502` | Ошибка LLM-провайдера (timeout, rate limit, неверный ключ) |

---

## Демо-сценарии

Все примеры работают с `LLM_PROVIDER=fake` (без API-ключа).

### Сценарий 1: Уточнение страны (главный MVP-кейс)

```bash
# Вопрос без страны --> бот спрашивает
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo-1", "message": "Какая стипендия?"}' | python3 -m json.tool
```

Ожидаемый `status`: `"needs_clarification"`

### Сценарий 2: Вопрос с указанием страны

```bash
# Германия
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo-2", "message": "Какая стипендия в Германии?"}' | python3 -m json.tool

# Франция
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo-3", "message": "Какая стипендия во Франции?"}' | python3 -m json.tool
```

Ответы содержат **1200 €** и **1300 €** соответственно. Источники (`sources`) указывают на разные файлы.

### Сценарий 3: Тема без страны

```bash
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo-4", "message": "Когда дедлайн?"}' | python3 -m json.tool
```

Ожидаемый `status`: `"answered"`, в ответе -- 25 апреля.

### Сценарий 4: Multi-turn диалог (контекст сессии)

```bash
SESSION="demo-multiturn"

# Шаг 1: устанавливаем контекст (Германия)
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d "{\\"session_id\\": \\\"$SESSION\\\", \\\"message\\\": \\\"Расскажи про стажировку в Германии\\\"}"

# Шаг 2: follow-up без страны -- бот помнит контекст
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d "{\\"session_id\\": \\\"$SESSION\\\", \\\"message\\\": \\\"Какая там стипендия?\\\"}" | python3 -m json.tool
```

Второй запрос должен вернуть `"answered"` с данными по Германии -- без уточнения.

### Сценарий 5: Вопрос вне базы знаний

```bash
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo-5", "message": "Есть ли стажировка в Испании?"}' | python3 -m json.tool
```

Ожидаемый `status`: `"not_found"`.

---

## Конфигурация LLM

Все настройки -- через `.env`. Провайдер выбирается фабрикой `app/infrastructure/llm/factory.py`.

### Режимы работы

#### Без API-ключа (демо / тесты)

```dotenv
LLM_PROVIDER=fake
```

Возвращает контент документа напрямую, без вызова LLM. Детерминированный, мгновенный.

#### OpenAI

```dotenv
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
LLM_TEMPERATURE=0.0
LLM_TIMEOUT_SECONDS=30
```

#### Любой OpenAI-compatible API (vLLM, Ollama, LM Studio, Azure)

```dotenv
LLM_PROVIDER=openai
OPENAI_API_KEY=not-needed
OPENAI_BASE_URL=http://localhost:1234/v1
OPENAI_MODEL=mistral-7b
```

### Все переменные окружения

| Переменная | По умолчанию | Описание |
|---|---|---|
| `LLM_PROVIDER` | `openai` | `openai` или `fake` |
| `OPENAI_API_KEY` | -- | API-ключ |
| `OPENAI_MODEL` | `gpt-4o-mini` | Название модели |
| `OPENAI_BASE_URL` | -- | URL для совместимых API (пусто = OpenAI) |
| `LLM_TEMPERATURE` | `0.0` | Детерминированный режим для RAG |
| `LLM_TIMEOUT_SECONDS` | `30` | Таймаут LLM-запроса |
| `KNOWLEDGE_BASE_DIR` | `knowledge_base/raw` | Путь к папке с .txt файлами KB |
| `LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `MAX_MESSAGE_LENGTH` | `2000` | Максимальная длина сообщения |
| `SESSION_TTL_MINUTES` | `60` | Резерв для Redis-реализации |

---

## Тесты

```bash
# Все тесты
make test

# По группам
make test-unit         # без сети, без диска (фикстуры)
make test-integration  # полный HTTP pipeline

# Напрямую
pytest tests/ -v
pytest tests/unit/test_graph.py -v -k "germany"

# smoke-тест работоспособности /chat
test_manual.sh

Запуск: chmod +x test_manual.sh && ./test_manual.sh
```

### Покрытие критериев ТЗ

| Критерий ТЗ | Тест-файл | Описание |
|---|---|---|
| Стипендия Германии = 1200 € | `test_graph.py`, `test_session_flow.py` | `test_stipend_with_germany_answers_1200` |
| Стипендия Франции = 1300 € | `test_graph.py`, `test_session_flow.py` | `test_stipend_with_france_answers_1300` |
| Контекст сессии (multi-turn) | `test_graph.py`, `test_session_flow.py` | `test_context_followup_uses_previous_country` |
| Нет галлюцинаций с числами | `test_graph.py` | `test_answer_does_not_include_unseen_numbers` |
| LLM не вызывается при clarification | `test_graph.py` | `test_no_llm_call_when_clarification_needed` |
| Germany routing не смешивается | `test_retriever.py` | `test_germany_query_retrieves_germany_only` |
| France routing не смешивается | `test_retriever.py` | `test_france_query_retrieves_france_only` |

> Тесты используют `LLM_PROVIDER=fake` и фикстуры из `tests/fixtures/sample_docs.py`. API-ключ не требуется.

---

## Eval-набор (оценка качества)

```bash
# Стандартный прогон
make eval

# С деталями ответов
make eval-verbose

# Остановиться на первом critical-провале
make eval-fail-fast
```

Eval-runner прогоняет `evals/golden_dataset.yaml` -- 23 сценария, 18 из которых критические (обязательные для MVP).

**Пример вывода:**

```text
══════════════════════════════════════════════════════════════════
 RAG Chatbot -- Eval Runner
 Dataset : golden_dataset.yaml  |  23 кейсов, 18 critical

 ✓ PASS  [clarification]  stipend_no_country
 ✓ PASS  [routing     ]   stipend_germany
 ✓ PASS  [routing     ]   stipend_france
 ...

 MVP-метрики:
 ✓  Clarification accuracy           100%  (4/4)
 ✓  Country routing accuracy         100%  (7/7)
 ✓  Not_found correctness            100%  (2/2)
 ✓  Multi-turn accuracy              100%  (4/4)

 ✅ Все critical-тесты пройдены. MVP-качество подтверждено.
```

---

## База знаний

Файлы в `knowledge_base/raw/` (соответствует `data/` из ТЗ):

| Файл | Тема | Страна | Ключевые данные |
|---|---|---|---|
| `general_info.txt` | О программе CdekStart | -- | Анкета, резюме, два этапа отбора |
| `deadlines.txt` | Дедлайны | -- | Подача до 25 апреля, старт 1 июня |
| `benefits.txt` | Льготы | -- | Жильё, проезд, страховка, сертификат |
| `germany_rules.txt` | Правила -- Германия | 🇩🇪 Берлин | Стипендия 1200 €, налог 15%, виза D |
| `france_rules.txt` | Правила -- Франция | 🇫🇷 Париж | Стипендия 1300 €, налог 20%, виза VLS-TS |

Документы по Германии и Франции намеренно похожи по структуре -- это ключевой тестовый кейс на отсутствие смешения данных.

---

## Ключевые решения

### Почему детерминированный routing, а не vector search?

При 5 коротких документах embedding-поиск ненадёжен -- модели сложно разделить "стипендия Германии" и "стипендия Франции" по семантике. Детерминированный фильтр по metadata (`country=germany`) даёт 100% точность routing.

Архитектура не закрывает путь к векторному поиску -- `InMemoryRetriever` реализует `Retriever Protocol`, его можно заменить на vector-based без правки агента.

### Почему LangGraph, а не цепочка функций?

LangGraph даёт **явный граф состояний** с conditional branches:

- clarification-ветка (без вызова LLM) и answered-ветка -- отдельные пути

- MemorySaver checkpointer хранит state per thread_id

- Граф легко расширять (добавить retry-логику, новые ноды) без рефакторинга

### Как устроена защита от галлюцинаций?

Три уровня:

1. **Retriever** не возвращает документ, если страна не задана --> LLM вызвать нечем

2. **Системный промпт** (`app/agent/prompts/system.txt`) запрещает LLM использовать внешние знания

3. **Grounding validator** (`nodes/validate.py`) сравнивает числа в ответе с числами в контексте -- обнаруженная галлюцинация заменяется на "нет информации"

### Как работает multi-turn контекст?

`InMemoryMemoryStore` хранит `SessionContext` per `session_id`. Каждый диалоговый ход:

1. `load_context` -- загружает сессию (содержит `last_country`)

2. `detect_intent` -- если в сообщении нет явной страны, берёт `last_country` из сессии

3. `update_memory` -- сохраняет обнаруженную страну в `last_country`

Таким образом "Германия" из первого сообщения применяется к следующим вопросам без страны.

---

## Ограничения MVP

| Ограничение | Причина / Как решить |
|---|---|
| Сервис задуман для русскоязычных пользователей (вся Knowledge Base на русском, промпты на русском, ТЗ на русском). Поддержка смешанного ввода не была требованием. | INTENT_KEYWORDS в rag/intent.py содержат только русские ключевые слова. Английские не матчятся и выдаётся UNKNOWN |
| In-memory сессии сбрасываются при рестарте | Заменить `InMemoryMemoryStore` на Redis |
| `--workers 1` в Dockerfile | In-memory store не шарится между процессами. При нескольких worker'ах сессии будут несогласованны. Решение: Redis |
| LLM провайдеры: только `openai` и `fake` | Добавить `app/infrastructure/llm/anthropic.py` или `local.py` по аналогии |
| Только `.txt` документы | Добавить PDF/DOCX loader в `rag/ingestion.py` |
| Нет стриминга ответа | FastAPI SSE или WebSocket |
| Один endpoint `POST /chat` | Достаточно для MVP |
| Нет авторизации | Добавить API-key middleware |
| `LLM_PROVIDER=fake` возвращает сырой текст документа | Приемлемо для тестов и демо; с реальным LLM ответы будут сформулированы |

---

## Устранение проблем

**`docker-compose up` завершается с ошибкой "cannot find .env"**

--> Выполни `cp .env.example .env`

**Сервис стартует, но `/chat` возвращает 500 с "KnowledgeBaseError"**

--> Проверь, что файлы в `knowledge_base/raw/` существуют. Убедись, что `KNOWLEDGE_BASE_DIR=knowledge_base/raw` в `.env`.

**Ответ всегда `needs_clarification` даже с указанной страной**

--> Проверь правописание: детектор ищет подстроки "германия/германии", "берлин", "germany", "berlin". Все сравнения case-insensitive.

**LLM возвращает `502` с ошибкой таймаута**

--> Увеличь `LLM_TIMEOUT_SECONDS=60` в `.env`, или переключись на `LLM_PROVIDER=fake` для проверки без LLM.

**`make eval` завершается с ошибкой "No module named yaml"**

--> Выполни `pip install -e ".[dev]"` (pyyaml входит в dev-зависимости).

**Тесты не запускаются: "ModuleNotFoundError: No module named 'app'"**

--> Запускай тесты из корня репозитория: `cd rag-chatbot && pytest tests/`

---

## Команды Makefile

```text
make up              # docker-compose up --build
make down            # остановить контейнеры
make run             # uvicorn локально с --reload
make test            # все тесты
make test-unit       # только unit
make test-integration # только integration
make lint            # ruff check
make check           # lint + mypy
make eval            # прогон golden dataset (MVP-качество)
make eval-verbose    # eval + детали ответов
```

---

## Дальнейшее развитие

- **Redis** -- персистентные сессии, масштабирование на несколько workers

- **Vector store** (Chroma/PGVector) -- embedding-retrieval для больших KB

- **Hybrid search** -- BM25 + embeddings

- **Streaming** -- SSE-ответы для длинных генераций

- **OpenTelemetry** -- распределённая трассировка (trace_id через весь стек)

- **Feedback loop** -- оценка качества ответов пользователем --> дообучение

- **Multi-tenant** -- изоляция сессий и KB по организациям

