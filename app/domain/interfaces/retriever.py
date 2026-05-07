"""Контракт retrieval-слоя"""


from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.domain.models.document import RetrievedDocument


@runtime_checkable
class Retriever(Protocol):
    """
    Поиск документов KB по теме и (опционально) стране.

    MVP-реализация - это детерминированный фильтр по metadata
    (app/rag/retriever.py::InMemoryRetriever). В будущем тот же контракт
    реализует embedding/vector-store retriever без правок вызывающего кода.
    """

    def retrieve(
        self,
        *,
        topic: str,
        country: str | None,
        query: str,
        top_k: int = 5,
    ) -> list[RetrievedDocument]:
        """
        Args:
            topic: тема, уже определённая intent-детектором.
            country: страна, если известна; None для странозависимых тем
                сигнализирует "контекста не хватает" - retriever возвращает [].
            query: оригинальный текст пользователя для scoring.
            top_k: максимум документов в выдаче.
        """
        ...