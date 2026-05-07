"""
app/core/exceptions.py

Доменные исключения приложения
"""


from __future__ import annotations


class AppError(Exception):
    """Базовый класс ошибок приложения. Несёт http-status и стабильный код"""

    status_code: int = 500
    error_code: str = "internal_error"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationError(AppError):
    """Невалидный вход от клиента (например, пустое сообщение)"""

    status_code = 422
    error_code = "validation_error"


class KnowledgeBaseError(AppError):
    """Проблемы при загрузке/индексировании KB. Ловится только при старте"""

    status_code = 500
    error_code = "knowledge_base_error"


class LLMProviderError(AppError):
    """Ошибка обращения к LLM-провайдеру (timeout / rate limit / invalid key)"""

    status_code = 502
    error_code = "llm_provider_error"


class GroundingViolationError(AppError):
    """Ответ LLM не подтверждается retrieved-контекстом. Заменяется отказом"""

    status_code = 500
    error_code = "grounding_violation"


