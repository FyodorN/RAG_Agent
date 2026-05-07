"""
app/api/chat.py

FastAPI endpoint POST /chat.

Слой API отвечает только за HTTP-контракт:
  - валидация входящего JSON через Pydantic;
  - вызов use-case (await);
  - маппинг доменных исключений в HTTP-ответы;
  - возврат ответа.

Чёткий pipeline входа: Pydantic -> guard_user_input -> use_case.execute()

    Даёт Гарантии:
   - длина сообщения контролируется дважды (Pydantic + security)
   - вход очищен (trim, null bytes, whitespace)
   - единая точка для future security (prompt injection и т.д.)


    Фишки решения:

1. Не используем middleware и избегаешь:
    ломания request body;
    скрытой магии FastAPI;
    проблем с future streaming;

2. API слой остаётся тонким, но безопасным

Не протаскиваем security внутрь: LangGraph, use_case, retriever
Даёт чистую границу слоя.

3. ValidationError обрабатывается локально, потому что:
    это user input error (422);
    не должен идти как "internal error";
    не должен логироваться как критический;


Слой API НЕ знает о LangGraph, RAG, LLM или базе знаний.
Вся бизнес-логика -- в application/use_cases и ниже.

Маппинг исключений:
  ValidationError -> 422 (обрабатывается локально, до глобального handler)
  AppError        -> exc.status_code (500, 502 etc.)
  Exception       -> 500 без деталей (defence in depth)
"""


from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.application.use_cases.chat import ChatUseCase
from app.core.exceptions import AppError, ValidationError
from app.core.security import guard_user_input
from app.dependencies import get_chat_use_case

router = APIRouter()


# ─── Pydantic-схемы ───────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    """Входящий запрос к /chat."""
    message: str = Field(
        ...,
        min_length=1,
        max_length=2000,        # совпадает с MAX_MESSAGE_LENGTH в config.py
        description="Вопрос пользователя",
    )
    session_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Идентификатор сессии диалога",
    )


class Source(BaseModel):
    """Источник ответа: файл KB и фрагмент текста."""
    file: str
    snippet: str


class ChatResponse(BaseModel):
    """
    Ответ API согласно API_CONTRACT.
    status: "answered" | "needs_clarification" | "not_found"
    """
    answer: str
    status: str
    need_clarification: bool
    clarification_question: Optional[str]
    sources: List[Source]
    session_id: str


# ─── Endpoint ────────────────────────────────────────────────────────────────

@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Задать вопрос чат-боту",
    description=(
        "Основной endpoint RAG-агента. "
        "Поддерживает session-based диалог (multi-turn context через session_id)."
    ),
)
async def chat(
    request: ChatRequest,
    use_case: ChatUseCase = Depends(get_chat_use_case),
) -> ChatResponse:
    """
    Принимает вопрос, прогоняет через граф агента, возвращает ответ.

    Pydantic автоматически вернёт 422 при невалидном запросе
    (пустой message, отсутствующий session_id) -- до вызова use_case.
    """
    try:
        # ── SECURITY: валидация и санитизация до бизнес-логики ───────────
        # guard_user_input: проверка длины + trim + удаление null-bytes.
        # ValidationError маппим в 422 локально -- это user-error, не
        # internal-error, поэтому не должен логироваться как критический.
        try:
            sanitized_message = guard_user_input(request.message)
        except ValidationError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"error": exc.error_code, "message": exc.message},
            ) from exc

        # ── USE CASE ──────────────────────────────────────────────────────
        # Единственный вызов execute() -- с санитизированным сообщением.
        # request_id пробрасывается через request.state (middleware),
        # внутрь use_case не передаётся (будет реализовано через ContextVar).
        result = await use_case.execute(
            message=sanitized_message,
            session_id=request.session_id,
        )

        return ChatResponse(**result)

    except AppError as exc:
        # Доменные ошибки несут собственный HTTP status и читаемый код
        raise HTTPException(
            status_code=exc.status_code,
            detail={"error": exc.error_code, "message": exc.message},
        ) from exc

    except Exception as exc:
        # Непредвиденные ошибки -- 500 без раскрытия деталей
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "internal_error", "message": "Внутренняя ошибка сервера"},
        ) from exc

