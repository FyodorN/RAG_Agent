"""
app/domain/interfaces/memory.py

Контракт (Protocol) хранилища сессий.

Зачем Protocol, а не ABC?
  Protocol -- duck typing: реализация не обязана наследовать MemoryStore,
  главное -- совпадение сигнатур методов. Это упрощает тестовые заглушки.

Зачем async?
  MemoryStore может быть Redis (async I/O). Async-интерфейс позволяет
  заменить InMemoryMemoryStore на Redis без изменения вызывающего кода
  (нод графа и use-case).

Реализации:
  - MVP:        app/infrastructure/memory/in_memory.py
  - Production: app/infrastructure/memory/redis.py (будущее)
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.domain.models.chat import SessionContext


@runtime_checkable
class MemoryStore(Protocol):
    """
    Async-хранилище контекста диалога.

    Каждый session_id -- отдельная сессия (= LangGraph thread_id).
    get() никогда не возвращает None: если сессия не существует,
    создаётся пустая. Это упрощает все вызовы -- не нужна проверка на None
    """

    async def get(self, session_id: str) -> SessionContext:
        """
        Вернуть SessionContext по session_id.
        Если не найден -- создать пустой (auto-create семантика)
        """
        ...

    async def save(self, ctx: SessionContext) -> None:
        """Сохранить (создать или обновить) SessionContext"""
        ...

    async def delete(self, session_id: str) -> None:
        """Удалить сессию. Используется при явном сбросе или TTL-cleanup"""
        ...