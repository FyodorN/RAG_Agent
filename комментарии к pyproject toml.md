## **Ключевые решения**



Почему выбран Hatch, а не Poetry



Для этого MVP я выбрал Hatch.



### Причины:

### 1\. Современный PEP 621 first подход



\[project] используется нативно, без legacy-структур.



### 2\. Легче и быстрее Poetry



Для backend MVP важны:

* быстрый install
* меньше магии
* меньше vendor lock



### 3\. Хорошо подходит для CI/CD и Docker



Hatch проще в контейнерах и automation pipeline.



### 4\. Не перегружает проект



Poetry хорош, но для MVP часто избыточен.







## Почему такие зависимости



### Основные



FastAPI + Uvicorn

&#x09;API runtime.



Pydantic + pydantic-settings

&#x09;Config + schemas.



LangGraph - Граф агента.



OpenAI

&#x09;Базовый LLM provider.

&#x09;(потом можно добавить Anthropic/Gemini без ломки структуры)



ChromaDB

&#x09;Самый быстрый старт для MVP RAG.



httpx

&#x09;внешние запросы / health / adapters.



tenacity

&#x09;retry policy для LLM и сетевых вызовов.





### Dev зависимости



#### Ruff



Заменяет:



* flake8
* isort
* pycodestyle
* частично black-style checks



Минимум инструментов = быстрее pipeline.



#### MyPy



Для backend архитектуры строгая типизация особенно полезна:



* interfaces
* service contracts
* DTO
* graph state





#### Pytest - Стандарт де-факто.





### Почему не добавлены лишние библиотеки



Специально отсутствуют:



* alembic
* sqlalchemy
* celery
* prometheus stack
* sentry sdk
* black
* isort
* pyright
* pandas
* numpy



Потому что сейчас это MVP, а не enterprise перегруз.





### Это хороший pyproject для задачи проекта



#### Обеспечивает Баланс:

* современно
* минимально
* production-like
* быстро стартует
* легко масштабируется



