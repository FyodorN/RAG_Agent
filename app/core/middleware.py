"""
app/core/middleware.py

Middleware слой для:
  - request tracing (request_id)
  - latency измерений
  - structured logging контекста запроса

Почему это важно:
  Без request_id невозможно трассировать запрос через систему
  (API --> use_case --> LLM --> retriever)

  Без latency:
  - невозможно анализировать SLA
  - невозможно ловить деградации

  Без structured logging:
  - логи не агрегируются нормально
  - невозможно строить метрики

Middleware НЕ занимается:
    - бизнес-логикой
    - валидацией (это уже сделано в API слое)
"""


from __future__ import annotations

import time
import uuid
from typing import Callable

from fastapi import Request, Response

from app.core.logging import get_logger


logger = get_logger(__name__)


async def request_context_middleware(
    request: Request,
    call_next: Callable,
) -> Response:
    """
    Основной middleware:

    Делает:
      1. Генерирует request_id
      2. Засекает latency
      3. Прокидывает request_id в response header
      4. Логирует каждый запрос в structured формате

    Важно:
      request.state используется как shared-контекст между слоями
      (можно читать в use_case, LLM и т.д.)
    """

    # ─────────────────────────────────────────────────────────────
    # 1. request_id
    # ─────────────────────────────────────────────────────────────
    request_id = str(uuid.uuid4())

    # сохраняем в request.state (доступно везде ниже)
    request.state.request_id = request_id

    # ─────────────────────────────────────────────────────────────
    # 2. старт таймера
    # ─────────────────────────────────────────────────────────────
    start_time = time.perf_counter()

    # Попытаемся вытащить session_id (если есть)
    session_id = None
    try:
        if request.method == "POST" and request.url.path == "/chat":
            body = await request.json()
            session_id = body.get("session_id")
    except Exception:
        # не ломаем pipeline если body нельзя прочитать
        pass

    try:
        # ─────────────────────────────────────────────────────────
        # 3. основной вызов
        # ─────────────────────────────────────────────────────────
        response = await call_next(request)

        status_code = response.status_code

    except Exception as exc:
        # даже при ошибке считаем latency и логируем
        status_code = 500

        latency_ms = (time.perf_counter() - start_time) * 1000

        logger.error(
            "request_failed",
            extra={
                "request_id": request_id,
                "path": request.url.path,
                "method": request.method,
                "session_id": session_id,
                "status_code": status_code,
                "latency_ms": round(latency_ms, 2),
                "error": str(exc),
            },
        )
        raise

    # ─────────────────────────────────────────────────────────────
    # 4. latency
    # ─────────────────────────────────────────────────────────────
    latency_ms = (time.perf_counter() - start_time) * 1000

    # ─────────────────────────────────────────────────────────────
    # 5. добавляем request_id в response
    # ─────────────────────────────────────────────────────────────
    response.headers["X-Request-ID"] = request_id

    # ─────────────────────────────────────────────────────────────
    # 6. structured logging
    # ─────────────────────────────────────────────────────────────
    logger.info(
        "request_completed",
        extra={
            "request_id": request_id,
            "path": request.url.path,
            "method": request.method,
            "session_id": session_id,
            "status_code": status_code,
            "latency_ms": round(latency_ms, 2),
        },
    )

    return response


