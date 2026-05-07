"""
app/main.py

Точка запуска FastAPI-приложения.

create_app() -- фабрика приложения:
  Создаёт и конфигурирует FastAPI instance.
  Паттерн "фабрика" позволяет создавать изолированные экземпляры в тестах.

Порядок инициализации:
  1. configure_logging() -- JSON-логи до любых событий приложения.
  2. Middleware (CORS).
  3. Exception handlers (AppError --> HTTP).
  4. Routers (chat, health).

Примечание о --workers:
  При запуске uvicorn с --workers > 1 каждый worker имеет
  собственный InMemoryMemoryStore (данные не разделяются между процессами).
  Для MVP используем --workers 1. Для production --> Redis MemoryStore.

    Имеем также:
- request_id генерируется на каждый запрос и доступен:
    в логах, в request.state.request_id, в header X-Request-ID;

- latency: "latency_ms": 42.17

- structured logging. Теперь каждый лог запроса:
    {
    "message": "request_completed",
    "request_id": "...",
    "session_id": "...",
    "path": "/chat",
    "status_code": 200,
    "latency_ms": 35.12
    }

- Есть трассируемость. МОжно:
    связать API --> use_case --> LLM через request_id;
    дебажить конкретный user request;
    строить метрики;

"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.chat import router as chat_router
from app.core.exceptions import AppError
from app.core.logging import configure_logging, get_logger
from app.core.security import guard_user_input
from app.core.middleware import request_context_middleware


logger = get_logger(__name__)


def create_app() -> FastAPI:
    # Настраиваем JSON-логирование до создания app -->
    # чтобы все события startup тоже логировались в JSON-формате.
    configure_logging()

    app = FastAPI(
        title="RAG Chatbot",
        description="MVP RAG-агент: консультации по программе стажировки CdekStart",
        version="0.1.0",
    )

    # ─── Middleware ────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],     # TODO: ограничить конкретными доменами в production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


    # --- Observability middleware ---
    app.middleware("http")(request_context_middleware)


    # ─── Exception Handlers ───────────────────────────────────────────
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        """
        Централизованный обработчик доменных ошибок.
        Маппит AppError и подклассы в HTTP-ответы с правильным status_code.

        Без этого обработчика AppError упал бы как 500 без нужного статуса.
        Пример: KnowledgeBaseError (500), LLMProviderError (502), ValidationError (422).
        """
        logger.error(
            "app_error",
            extra={
                "error_code": exc.error_code,
                "message": exc.message,
                "details": exc.details,
            },
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.error_code, "message": exc.message},
        )

    # ─── Routers ──────────────────────────────────────────────────────
    app.include_router(chat_router)

    # ─── Health check ─────────────────────────────────────────────────
    @app.get("/health", summary="Health check", tags=["ops"])
    async def health() -> dict:
        """
        Простая проверка: сервис запущен и отвечает.
        Используется Docker HEALTHCHECK и внешними мониторингами.
        """
        return {"status": "ok"}

    logger.info("app_started", extra={"version": "0.1.0"})
    return app


app = create_app()


