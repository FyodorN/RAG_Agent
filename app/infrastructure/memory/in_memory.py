"""
app/infrastructure/memory/in_memory.py

Async in-memory реализация MemoryStore.

Хранит SessionContext в словаре в RAM. Данные живут пока процесс запущен.

Когда заменять на Redis?
  Когда нужна: персистентность между перезапусками, горизонтальное
  масштабирование (несколько worker-процессов), TTL-eviction.

asyncio.Lock vs threading.Lock:
  В async-коде нужен asyncio.Lock (не threading.Lock).
  threading.Lock блокирует event loop; asyncio.Lock -- нет.
  Даже для in-memory dict Lock нужен: несколько корутин могут
  конкурентно обращаться к одной сессии в одном event loop.
"""


from __future__ import annotations

import asyncio

from app.domain.models.chat import SessionContext


class InMemoryMemoryStore:
    """
    Async in-memory реализация MemoryStore (Protocol-совместимая).

    Не наследует MemoryStore напрямую -- достаточно duck typing (Protocol).
    """

    def __init__(self) -> None:
        # Словарь: session_id -> SessionContext
        self._store: dict[str, SessionContext] = {}
        # asyncio.Lock -- защита от race conditions в async-контексте
        self._lock = asyncio.Lock()


    async def get(self, session_id: str) -> SessionContext:
        """
        Возвращает сессию или создаёт новую пустую (auto-create).

        Зачем auto-create?
          Упрощает вызывающий код: не нужна проверка `if session is None`.
          Первый запрос любого пользователя автоматически создаёт сессию
        """
        async with self._lock:
            if session_id not in self._store:
                self._store[session_id] = SessionContext(session_id=session_id)
            return self._store[session_id]


    async def save(self, ctx: SessionContext) -> None:
        """
        Сохраняет/обновляет SessionContext.
        Вызывается нодой update_memory после каждого хода диалога
        """
        async with self._lock:
            self._store[ctx.session_id] = ctx


    async def delete(self, session_id: str) -> None:
        """Удаляет сессию. dict.pop с default=None безопасен для несуществующего ключа"""
        async with self._lock:
            self._store.pop(session_id, None)