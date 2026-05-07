"""
app/dependencies.py

Dependency Injection: точка сборки всех зависимостей FastAPI.

@lru_cache -- singleton-паттерн:
  get_retriever():  загружает KB один раз, потом отдаёт тот же объект.
  get_memory():     один store на весь процесс (сессии общие между запросами).
  get_llm():        один LLM-клиент (один HTTP connection pool).

get_chat_use_case() -- НЕ кэшируется:
  Каждый запрос получает новый ChatUseCase.
  Внутри он использует lru_cache singleton'ы (retriever, memory, llm).
  Это безопасно для concurrent запросов (нет общего изменяемого состояния в use-case).
"""


from __future__ import annotations

from functools import lru_cache

from app.application.use_cases.chat import ChatUseCase
from app.config import get_settings
from app.infrastructure.llm.factory import LLMFactory
from app.infrastructure.memory.in_memory import InMemoryMemoryStore
from app.rag.ingestion import load_documents
from app.rag.retriever import InMemoryRetriever


@lru_cache(maxsize=1)
def get_retriever() -> InMemoryRetriever:
    """
    Загружает все документы KB с диска и создаёт retriever.
    lru_cache гарантирует: диск читается ровно один раз при первом запросе.
    """
    docs = load_documents()
    return InMemoryRetriever(docs)


@lru_cache(maxsize=1)
def get_memory() -> InMemoryMemoryStore:
    """
    Создаёт in-memory store сессий.
    Singleton обязателен: все запросы должны разделять один store,
    иначе session context не работает между запросами.
    """
    return InMemoryMemoryStore()


@lru_cache(maxsize=1)
def get_llm():
    """
    Создаёт LLM-провайдер согласно LLM_PROVIDER из .env.
    Singleton: один HTTP-клиент на весь процесс (экономим connection pool).
    """
    settings = get_settings()
    return LLMFactory.create(settings)


def get_chat_use_case() -> ChatUseCase:
    """
    Собирает ChatUseCase с зависимостями.
    Вызывается FastAPI Depends() при каждом запросе к /chat.
    Не кэшируется: использует singleton'ы выше.
    """
    return ChatUseCase(
        retriever=get_retriever(),
        memory=get_memory(),
        llm=get_llm(),
    )



    