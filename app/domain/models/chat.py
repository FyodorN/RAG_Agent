"""
app/domain/models/chat.py

Доменные модели чата.

Эти модели - внутренние. Они НЕ совпадают с API-схемами:
  - api/schemas/chat.py (ChatRequest/ChatResponse) - публичный контракт;
  - доменные модели - то, чем оперирует бизнес-логика.
"""


from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Role = Literal["user", "assistant", "system"]


class Message(BaseModel):
    """Одно сообщение в истории диалога."""

    model_config = ConfigDict(frozen=True)

    role: Role
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SessionContext(BaseModel):
    """
    Состояние сессии между запросами.

    Минимум для MVP:
      - история сообщений (для последующего LLM-контекста);
      - last_country - чтобы реализовать сценарий
        "Расскажи про Германию" → "А стипендия?".
    """

    session_id: str
    messages: list[Message] = Field(default_factory=list)
    last_country: str | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def append(self, message: Message) -> None:
        self.messages.append(message)
        self.updated_at = datetime.now(timezone.utc)

    def trim(self, max_messages: int) -> None:
        """Срезаем старую историю, чтобы не разрастался контекст LLM."""
        if len(self.messages) > max_messages:
            self.messages = self.messages[-max_messages:]

