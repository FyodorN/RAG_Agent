"""
Детерминированный in-memory retriever для MVP.

Пайплайн:
  1. Фильтруем документы по topic.
  2. Если topic принадлежит COUNTRY_DEPENDENT_TOPICS:
       - country=None -> [] (вызывающий код решает, спрашивать ли уточнение);
       - иначе фильтр по country.
  3. Скор по пересечению токенов запроса и документа.
  4. Возвращаем top_k.

Embeddings сознательно НЕ используются:
  - 5 коротких файлов слишком мало для надёжного embedding-разделения
    Германии/Франции;
  - детерминированный фильтр по metadata даёт 100% точность routing
    при правильно определённой стране.

Контракт совместим с будущим vector-based retriever - заменяется
реализация без правки агента.

"""


from __future__ import annotations

import re
from collections.abc import Iterable

from app.core.constants import COUNTRY_DEPENDENT_TOPICS
from app.core.logging import get_logger
from app.domain.interfaces.retriever import Retriever
from app.domain.models.document import Document, RetrievedDocument


logger = get_logger(__name__)

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def _tokenize(text: str) -> set[str]:
    return {tok.lower() for tok in _TOKEN_RE.findall(text) if len(tok) > 2}


class InMemoryRetriever(Retriever):
    """In-memory реализация Retriever-протокола"""

    def __init__(self, documents: Iterable[Document]) -> None:
        self._documents: list[Document] = list(documents)
        if not self._documents:
            raise ValueError("InMemoryRetriever requires at least one document")

    def retrieve(
        self,
        *,
        topic: str,
        country: str | None,
        query: str,
        top_k: int = 5,
    ) -> list[RetrievedDocument]:
        # 1. Фильтр по теме.
        candidates = [d for d in self._documents if d.topic == topic]

        # 2. Фильтр по стране для странозависимых тем
        if topic in COUNTRY_DEPENDENT_TOPICS:
            if country is None:
                logger.debug(
                    "retriever_country_required_but_missing",
                    extra={"topic": topic},
                )
                return []
            candidates = [d for d in candidates if d.country == country]

        if not candidates:
            return []

        # 3. Скоринг по token overlap
        query_tokens = _tokenize(query)
        scored: list[RetrievedDocument] = []
        for doc in candidates:
            overlap = len(query_tokens & _tokenize(doc.content))
            # База 1.0, чтобы документ всё равно попадал даже без overlap
            # (нужно для коротких запросов вроде "когда дедлайн?")
            score = 1.0 + float(overlap)
            scored.append(RetrievedDocument(document=doc, score=score))

        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:top_k]

