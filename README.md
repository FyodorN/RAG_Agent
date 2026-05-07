\# RAG Chatbot -- FastAPI + LangGraph



> MVP RAG-агент для консультаций по программе международной стажировки \*\*CdekStart\*\*.  

> Отвечает строго по базе знаний, не галлюцинирует, поддерживает диалоговый контекст.



\---



\## Содержание



\- \[Что делает сервис](#что-делает-сервис)

\- \[Ключевые особенности](#ключевые-особенности)

\- \[Архитектура](#архитектура)

\- \[Структура проекта](#структура-проекта)

\- \[Быстрый старт](#быстрый-старт)

\- \[API Reference](#api-reference)

\- \[Демо-сценарии](#демо-сценарии)

\- \[Конфигурация LLM](#конфигурация-llm)

\- \[Тесты](#тесты)

\- \[Eval-набор (оценка качества)](#eval-набор-оценка-качества)

\- \[База знаний](#база-знаний)

\- \[Ключевые решения](#ключевые-решения)

\- \[Ограничения MVP](#ограничения-mvp)

\- \[Устранение проблем](#устранение-проблем)

\- \[Дальнейшее развитие](#дальнейшее-развитие)



\---



\## Что делает сервис



Сервис принимает текстовый вопрос пользователя и отвечает \*\*строго на основе 5 документов базы знаний\*\* программы стажировки.



\*\*Главный кейс:\*\* документы по Германии и Франции намеренно похожи по структуре, но содержат разные данные (стипендия, налог, виза). Бот должен \*\*не смешивать\*\* их и задавать уточняющий вопрос, если страна не указана.



| Запрос | Поведение |

|---|---|

| `"Какая стипендия?"` | ❓ Спрашивает страну |

| `"Какая стипендия в Германии?"` | ✅ Отвечает: 1200 €/мес |

| `"Какая стипендия во Франции?"` | ✅ Отвечает: 1300 €/мес |

| `"Когда дедлайн?"` | ✅ Отвечает без уточнения |

| `"Стажировка в Испании?"` | ℹ️ Нет информации в KB |

| `"Германия"` --> `"А стипендия?"` | ✅ Помнит контекст, отвечает про Германию |



\---



\## Ключевые особенности



\- \*\*Детерминированный routing\*\* -- страна и тема определяются без LLM (rule-based), LLM вызывается только для генерации ответа. Надёжнее и дешевле.

\- \*\*Двойная защита от смешения данных\*\* -- intent detector + retriever фильтруют по metadata (`country=germany/france`), а не по семантическому поиску.

\- \*\*Grounding validation\*\* -- числа в ответе LLM проверяются против retrieved-контекста. Галлюцинированное число --> ответ заменяется на "нет информации".

\- \*\*Multi-turn контекст\*\* -- `last\_country` сохраняется в сессии. Работает без повторного указания страны.

\- \*\*LLM-агностичность\*\* -- провайдер меняется через `.env` без изменения кода. Работает с OpenAI, любым OpenAI-compatible API (vLLM, Ollama, LM Studio) и тестовым fake-режимом.



\---



\## Архитектура



```

Client

&#x20; │

&#x20; ▼

POST /chat (FastAPI)          <-- валидация, security, HTTP-контракт

&#x20; │

&#x20; ▼

ChatUseCase                   <-- оркестрация, вызов графа

&#x20; │

&#x20; ▼

LangGraph Agent (StateGraph)

&#x20; │

&#x20; ├── load\_context            <-- загрузить SessionContext (last\_country)

&#x20; ├── detect\_intent           <-- rule-based: страна + тема + requires\_country

&#x20; ├── update\_memory           <-- сохранить last\_country в сессию

&#x20; ├── check\_ambiguity ──────────── requires\_country=True AND country=None

&#x20; │       │                                │

&#x20; │   \[continue]                    \[clarification]

&#x20; │       │                                │

&#x20; ├── retrieve\_documents             format\_response

&#x20; ├── generate\_answer                      │

&#x20; │       │                              END

&#x20; │   \[not\_found]

&#x20; │       │

&#x20; │   format\_response

&#x20; │       │

&#x20; ├── validate\_grounding       <-- числовая проверка: нет галлюцинаций

&#x20; └── format\_response ──────────────────────────────────────────── END

```



\*\*Слои приложения:\*\*



```

app/

├── api/           HTTP: Pydantic-схемы, endpoint, exception mapping

├── application/   Use-case: оркестрация одного запроса

├── agent/         LangGraph: граф, ноды, state, промпты

├── rag/           Retrieval: intent detection, ingestion, retriever

├── domain/        Контракты (Protocol) и доменные модели

├── infrastructure/ Реализации: LLM провайдеры, memory store

└── core/          Logging, exceptions, constants, security, middleware

```



\---



\## Структура проекта



```

rag-chatbot/

│

├── app/                          # Production-код

│   ├── main.py                   # FastAPI app factory

│   ├── config.py                 # Pydantic Settings (все env-переменные)

│   ├── dependencies.py           # DI: retriever, memory, llm, use\_case

│   │

│   ├── api/

│   │   └── chat.py               # POST /chat endpoint

│   │

│   ├── application/

│   │   └── use\_cases/chat.py     # ChatUseCase.execute()

│   │

│   ├── agent/

│   │   ├── graph.py              # build\_graph() -- сборка LangGraph

│   │   ├── state.py              # AgentState (TypedDict)

│   │   ├── nodes/                # Ноды: load\_context, detect\_intent, ...

│   │   └── prompts/              # system.txt, answer.txt, grounding.txt

│   │

│   ├── rag/

│   │   ├── intent.py             # Rule-based intent \& country detection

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

│       ├── middleware.py         # request\_id, latency logging

│       └── security.py          # Валидация и санитизация input

│

├── knowledge\_base/

│   └── raw/                      # 5 txt-файлов KB (соответствует data/ из ТЗ)

│

├── tests/

│   ├── fixtures/sample\_docs.py   # Документы для unit-тестов (без диска)

│   ├── unit/                     # test\_retriever.py, test\_intent.py, test\_graph.py

│   └── integration/              # test\_chat\_api.py, test\_session\_flow.py

│

├── evals/

│   ├── golden\_dataset.yaml       # 23 эталонных сценария

│   └── run\_evals.py              # Eval runner (python -m evals.run\_evals)

│

├── .env.example                  # Шаблон конфигурации

├── docker-compose.yml

├── Dockerfile

├── Makefile

└── pyproject.toml

```



> \*\*Примечание:\*\* ТЗ предписывает папку `data/` для базы знаний.  

> В этом проекте использована более организованная структура `knowledge\_base/raw/`,  

> что соответствует production-практике. Путь настраивается через `KNOWLEDGE\_BASE\_DIR` в `.env`.



\---



\## Быстрый старт



\### Требования

\- Docker + Docker Compose

\- (опционально) Python 3.12+ для локального запуска



\### 1. Клонировать и настроить



```bash

git clone <repo\_url>

cd rag-chatbot



\# Скопировать шаблон конфигурации

cp .env.example .env

```



По умолчанию `.env` содержит `LLM\_PROVIDER=fake` -- сервис запустится \*\*без API-ключа\*\*, отвечая контентом документов напрямую.



Чтобы использовать реальный LLM -- указать в `.env`:

```dotenv

LLM\_PROVIDER=openai

OPENAI\_API\_KEY=sk-...

```



\### 2. Запустить



```bash

docker-compose up --build

```



Сервис доступен на `http://localhost:8000`.



\### 3. Проверить



```bash

curl http://localhost:8000/health

\# {"status": "ok"}

```



\### Локальный запуск (без Docker)



```bash

pip install -e ".\[dev]"

cp .env.example .env

uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

```



\---



\## API Reference



\### `POST /chat`



\*\*Content-Type:\*\* `application/json`



\#### Request



```json

{

&#x20; "message": "Какая стипендия в Германии?",

&#x20; "session\_id": "user-123"

}

```



| Поле | Тип | Ограничения | Описание |

|---|---|---|---|

| `message` | string | 1–2000 символов | Вопрос пользователя |

| `session\_id` | string | 1–100 символов | ID сессии диалога (любая строка) |



> `session\_id` -- ключ для multi-turn контекста. Используй одинаковый ID в пределах одного разговора. Разные пользователи должны иметь разные ID.



\#### Response



```json

{

&#x20; "answer": "string",

&#x20; "status": "answered | needs\_clarification | not\_found",

&#x20; "need\_clarification": false,

&#x20; "clarification\_question": "string | null",

&#x20; "sources": \[

&#x20;   {"file": "germany\_rules.txt", "snippet": "Правила для локации..."}

&#x20; ],

&#x20; "session\_id": "user-123"

}

```



| `status` | Когда | `answer` содержит |

|---|---|---|

| `answered` | Найден документ, сгенерирован ответ | Ответ по теме |

| `needs\_clarification` | Тема зависит от страны, страна не указана | Текст уточняющего вопроса |

| `not\_found` | Тема не распознана или не в KB | "В базе знаний нет информации по этому вопросу." |



\#### HTTP-коды ошибок



| Код | Причина |

|---|---|

| `422` | Невалидный запрос (пустой message, отсутствует session\_id, message > 2000 символов) |

| `500` | Внутренняя ошибка сервера |

| `502` | Ошибка LLM-провайдера (timeout, rate limit, неверный ключ) |



\---



\## Демо-сценарии



Все примеры работают с `LLM\_PROVIDER=fake` (без API-ключа).



\### Сценарий 1: Уточнение страны (главный MVP-кейс)



```bash

\# Вопрос без страны --> бот спрашивает

curl -s -X POST http://localhost:8000/chat \\

&#x20; -H "Content-Type: application/json" \\

&#x20; -d '{"session\_id": "demo-1", "message": "Какая стипендия?"}' | python3 -m json.tool

```



Ожидаемый `status`: `"needs\_clarification"`



\### Сценарий 2: Вопрос с указанием страны



```bash

\# Германия

curl -s -X POST http://localhost:8000/chat \\

&#x20; -H "Content-Type: application/json" \\

&#x20; -d '{"session\_id": "demo-2", "message": "Какая стипендия в Германии?"}' | python3 -m json.tool



\# Франция

curl -s -X POST http://localhost:8000/chat \\

&#x20; -H "Content-Type: application/json" \\

&#x20; -d '{"session\_id": "demo-3", "message": "Какая стипендия во Франции?"}' | python3 -m json.tool

```



Ответы содержат \*\*1200 €\*\* и \*\*1300 €\*\* соответственно. Источники (`sources`) указывают на разные файлы.



\### Сценарий 3: Тема без страны



```bash

curl -s -X POST http://localhost:8000/chat \\

&#x20; -H "Content-Type: application/json" \\

&#x20; -d '{"session\_id": "demo-4", "message": "Когда дедлайн?"}' | python3 -m json.tool

```



Ожидаемый `status`: `"answered"`, в ответе -- 25 апреля.



\### Сценарий 4: Multi-turn диалог (контекст сессии)



```bash

SESSION="demo-multiturn"



\# Шаг 1: устанавливаем контекст (Германия)

curl -s -X POST http://localhost:8000/chat \\

&#x20; -H "Content-Type: application/json" \\

&#x20; -d "{\\"session\_id\\": \\"$SESSION\\", \\"message\\": \\"Расскажи про стажировку в Германии\\"}"



\# Шаг 2: follow-up без страны -- бот помнит контекст

curl -s -X POST http://localhost:8000/chat \\

&#x20; -H "Content-Type: application/json" \\

&#x20; -d "{\\"session\_id\\": \\"$SESSION\\", \\"message\\": \\"Какая там стипендия?\\"}" | python3 -m json.tool

```



Второй запрос должен вернуть `"answered"` с данными по Германии -- без уточнения.



\### Сценарий 5: Вопрос вне базы знаний



```bash

curl -s -X POST http://localhost:8000/chat \\

&#x20; -H "Content-Type: application/json" \\

&#x20; -d '{"session\_id": "demo-5", "message": "Есть ли стажировка в Испании?"}' | python3 -m json.tool

```



Ожидаемый `status`: `"not\_found"`.



\---



\## Конфигурация LLM



Все настройки -- через `.env`. Провайдер выбирается фабрикой `app/infrastructure/llm/factory.py`.



\### Режимы работы



\#### Без API-ключа (демо / тесты)



```dotenv

LLM\_PROVIDER=fake

```



Возвращает контент документа напрямую, без вызова LLM. Детерминированный, мгновенный.



\#### OpenAI



```dotenv

LLM\_PROVIDER=openai

OPENAI\_API\_KEY=sk-...

OPENAI\_MODEL=gpt-4o-mini

LLM\_TEMPERATURE=0.0

LLM\_TIMEOUT\_SECONDS=30

```



\#### Любой OpenAI-compatible API (vLLM, Ollama, LM Studio, Azure)



```dotenv

LLM\_PROVIDER=openai

OPENAI\_API\_KEY=not-needed

OPENAI\_BASE\_URL=http://localhost:1234/v1

OPENAI\_MODEL=mistral-7b

```



\### Все переменные окружения



| Переменная | По умолчанию | Описание |

|---|---|---|

| `LLM\_PROVIDER` | `openai` | `openai` или `fake` |

| `OPENAI\_API\_KEY` | -- | API-ключ |

| `OPENAI\_MODEL` | `gpt-4o-mini` | Название модели |

| `OPENAI\_BASE\_URL` | -- | URL для совместимых API (пусто = OpenAI) |

| `LLM\_TEMPERATURE` | `0.0` | Детерминированный режим для RAG |

| `LLM\_TIMEOUT\_SECONDS` | `30` | Таймаут LLM-запроса |

| `KNOWLEDGE\_BASE\_DIR` | `knowledge\_base/raw` | Путь к папке с .txt файлами KB |

| `LOG\_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` |

| `MAX\_MESSAGE\_LENGTH` | `2000` | Максимальная длина сообщения |

| `SESSION\_TTL\_MINUTES` | `60` | Резерв для Redis-реализации |



\---



\## Тесты



```bash

\# Все тесты

make test



\# По группам

make test-unit         # без сети, без диска (фикстуры)

make test-integration  # полный HTTP pipeline



\# Напрямую

pytest tests/ -v

pytest tests/unit/test\_graph.py -v -k "germany"


\# smoke-тест работоспособности /chat

test_manual.sh

Запуск: chmod +x test_manual.sh && ./test_manual.sh

```



\### Покрытие критериев ТЗ



| Критерий ТЗ | Тест-файл | Описание |

|---|---|---|

| Стипендия Германии = 1200 € | `test\_graph.py`, `test\_session\_flow.py` | `test\_stipend\_with\_germany\_answers\_1200` |

| Стипендия Франции = 1300 € | `test\_graph.py`, `test\_session\_flow.py` | `test\_stipend\_with\_france\_answers\_1300` |

| Контекст сессии (multi-turn) | `test\_graph.py`, `test\_session\_flow.py` | `test\_context\_followup\_uses\_previous\_country` |

| Нет галлюцинаций с числами | `test\_graph.py` | `test\_answer\_does\_not\_include\_unseen\_numbers` |

| LLM не вызывается при clarification | `test\_graph.py` | `test\_no\_llm\_call\_when\_clarification\_needed` |

| Germany routing не смешивается | `test\_retriever.py` | `test\_germany\_query\_retrieves\_germany\_only` |

| France routing не смешивается | `test\_retriever.py` | `test\_france\_query\_retrieves\_france\_only` |



> Тесты используют `LLM\_PROVIDER=fake` и фикстуры из `tests/fixtures/sample\_docs.py`. API-ключ не требуется.



\---



\## Eval-набор (оценка качества)



```bash

\# Стандартный прогон

make eval



\# С деталями ответов

make eval-verbose



\# Остановиться на первом critical-провале

make eval-fail-fast

```



Eval-runner прогоняет `evals/golden\_dataset.yaml` -- 23 сценария, 18 из которых критические (обязательные для MVP).



\*\*Пример вывода:\*\*



```

══════════════════════════════════════════════════════════════════

&#x20; RAG Chatbot -- Eval Runner

&#x20; Dataset : golden\_dataset.yaml  |  23 кейсов, 18 critical



&#x20; ✓ PASS  \[clarification]  stipend\_no\_country

&#x20; ✓ PASS  \[routing     ]   stipend\_germany

&#x20; ✓ PASS  \[routing     ]   stipend\_france

&#x20; ...



&#x20; MVP-метрики:

&#x20; ✓  Clarification accuracy           100%  (4/4)

&#x20; ✓  Country routing accuracy         100%  (7/7)

&#x20; ✓  Not\_found correctness            100%  (2/2)

&#x20; ✓  Multi-turn accuracy              100%  (4/4)



&#x20; ✅ Все critical-тесты пройдены. MVP-качество подтверждено.

```



\---



\## База знаний



Файлы в `knowledge\_base/raw/` (соответствует `data/` из ТЗ):



| Файл | Тема | Страна | Ключевые данные |

|---|---|---|---|

| `general\_info.txt` | О программе CdekStart | -- | Анкета, резюме, два этапа отбора |

| `deadlines.txt` | Дедлайны | -- | Подача до 25 апреля, старт 1 июня |

| `benefits.txt` | Льготы | -- | Жильё, проезд, страховка, сертификат |

| `germany\_rules.txt` | Правила -- Германия | 🇩🇪 Берлин | Стипендия 1200 €, налог 15%, виза D |

| `france\_rules.txt` | Правила -- Франция | 🇫🇷 Париж | Стипендия 1300 €, налог 20%, виза VLS-TS |



Документы по Германии и Франции намеренно похожи по структуре -- это ключевой тестовый кейс на отсутствие смешения данных.



\---



\## Ключевые решения



\### Почему детерминированный routing, а не vector search?



При 5 коротких документах embedding-поиск ненадёжен -- модели сложно разделить "стипендия Германии" и "стипендия Франции" по семантике. Детерминированный фильтр по metadata (`country=germany`) даёт 100% точность routing.



Архитектура не закрывает путь к векторному поиску -- `InMemoryRetriever` реализует `Retriever Protocol`, его можно заменить на vector-based без правки агента.



\### Почему LangGraph, а не цепочка функций?



LangGraph даёт \*\*явный граф состояний\*\* с conditional branches:

\- clarification-ветка (без вызова LLM) и answered-ветка -- отдельные пути

\- MemorySaver checkpointer хранит state per thread\_id

\- Граф легко расширять (добавить retry-логику, новые ноды) без рефакторинга



\### Как устроена защита от галлюцинаций?



Три уровня:

1\. \*\*Retriever\*\* не возвращает документ, если страна не задана --> LLM вызвать нечем

2\. \*\*Системный промпт\*\* (`app/agent/prompts/system.txt`) запрещает LLM использовать внешние знания

3\. \*\*Grounding validator\*\* (`nodes/validate.py`) сравнивает числа в ответе с числами в контексте -- обнаруженная галлюцинация заменяется на "нет информации"



\### Как работает multi-turn контекст?



`InMemoryMemoryStore` хранит `SessionContext` per `session\_id`. Каждый диалоговый ход:

1\. `load\_context` -- загружает сессию (содержит `last\_country`)

2\. `detect\_intent` -- если в сообщении нет явной страны, берёт `last\_country` из сессии

3\. `update\_memory` -- сохраняет обнаруженную страну в `last\_country`



Таким образом "Германия" из первого сообщения применяется к следующим вопросам без страны.



\---



\## Ограничения MVP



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

| `LLM\_PROVIDER=fake` возвращает сырой текст документа | Приемлемо для тестов и демо; с реальным LLM ответы будут сформулированы |



\---



\## Устранение проблем



\*\*`docker-compose up` завершается с ошибкой "cannot find .env"\*\*  

\--> Выполни `cp .env.example .env`



\*\*Сервис стартует, но `/chat` возвращает 500 с "KnowledgeBaseError"\*\*  

\--> Проверь, что файлы в `knowledge\_base/raw/` существуют. Убедись, что `KNOWLEDGE\_BASE\_DIR=knowledge\_base/raw` в `.env`.



\*\*Ответ всегда `needs\_clarification` даже с указанной страной\*\*  

\--> Проверь правописание: детектор ищет подстроки "германия/германии", "берлин", "germany", "berlin". Все сравнения case-insensitive.



\*\*LLM возвращает `502` с ошибкой таймаута\*\*  

\--> Увеличь `LLM\_TIMEOUT\_SECONDS=60` в `.env`, или переключись на `LLM\_PROVIDER=fake` для проверки без LLM.



\*\*`make eval` завершается с ошибкой "No module named yaml"\*\*  

\--> Выполни `pip install -e ".\[dev]"` (pyyaml входит в dev-зависимости).



\*\*Тесты не запускаются: "ModuleNotFoundError: No module named 'app'"\*\*  

\--> Запускай тесты из корня репозитория: `cd rag-chatbot \&\& pytest tests/`



\---



\## Команды Makefile



```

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



\---



\## Дальнейшее развитие



\- \*\*Redis\*\* -- персистентные сессии, масштабирование на несколько workers

\- \*\*Vector store\*\* (Chroma/PGVector) -- embedding-retrieval для больших KB

\- \*\*Hybrid search\*\* -- BM25 + embeddings

\- \*\*Streaming\*\* -- SSE-ответы для длинных генераций

\- \*\*OpenTelemetry\*\* -- распределённая трассировка (trace\_id через весь стек)

\- \*\*Feedback loop\*\* -- оценка качества ответов пользователем --> дообучение

\- \*\*Multi-tenant\*\* -- изоляция сессий и KB по организациям







