"""
app/domain/models/document.py

Доменная модель документа KB.

Каждый документ - не просто текст, а текст + явная metadata:
  - source: имя файла (стабильный id);
  - topic: общая/дедлайны/льготы/правила-страны;
  - country, city: для странозависимых документов.

Метадата критична: именно она, а не embeddings, гарантирует, что
бот не перепутает Германию и Францию.
"""


from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Document(BaseModel):
    """Один документ KB с metadata"""

    model_config = ConfigDict(frozen=True)

    source: str = Field(..., description="Имя файла, e.g. germany_rules.txt")
    topic: str = Field(..., description="general_info | deadlines | benefits | country_rules")
    country: str | None = Field(default=None, description="germany | france | None")
    city: str | None = Field(default=None, description="berlin | paris | None")
    content: str = Field(..., min_length=1)

    def snippet(self, max_chars: int = 240) -> str:
        """Короткий фрагмент для возврата в API.sources."""
        cleaned = " ".join(self.content.split())
        if len(cleaned) <= max_chars:
            return cleaned
        return cleaned[: max_chars - 1].rstrip() + "…"


class RetrievedDocument(BaseModel):
    """Документ, найденный retriever-ом, с весом релевантности"""

    model_config = ConfigDict(frozen=True)

    document: Document
    score: float = Field(..., ge=0.0)


