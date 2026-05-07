"""
3 уровня:

input guard
sanitation
timeout wrapper
"""


from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

from app.config import get_settings
from app.core.exceptions import ValidationError, LLMProviderError


settings = get_settings()


# ─────────────────────────────────────────────────────────────
# Input validation
# ─────────────────────────────────────────────────────────────

def validate_message_length(message: str) -> None:
    if not message:
        raise ValidationError("Message must not be empty")

    if len(message) > settings.max_message_length:
        raise ValidationError(
            f"Message too long (max {settings.max_message_length} chars)"
        )


def sanitize_input(message: str) -> str:
    """
    Минимальная санация:
    - trim
    - collapse whitespace
    - remove null bytes
    """
    sanitized = message.strip()
    sanitized = sanitized.replace("\x00", "")
    sanitized = " ".join(sanitized.split())

    return sanitized


# ─────────────────────────────────────────────────────────────
# Combined guard
# ─────────────────────────────────────────────────────────────

def guard_user_input(message: str) -> str:
    validate_message_length(message)
    return sanitize_input(message)


# ─────────────────────────────────────────────────────────────
# Timeout guard для LLM
# ─────────────────────────────────────────────────────────────

async def with_timeout(
    coro: Awaitable[Any],
    *,
    timeout: float | None = None,
) -> Any:
    """
    Универсальный timeout wrapper для LLM и внешних I/O операций.
    """
    timeout = timeout or settings.llm_timeout_seconds

    try:
        return await asyncio.wait_for(coro, timeout=timeout)

    except asyncio.TimeoutError as exc:
        raise LLMProviderError(
            "LLM request timeout",
            details={"timeout_seconds": timeout},
        ) from exc


        