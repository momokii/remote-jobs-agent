"""Shared application errors."""

from __future__ import annotations


class AppError(Exception):
    code = "app_error"

    def __init__(self, message: str = "", *, code: str | None = None) -> None:
        self.message = message or self.code
        if code is not None:
            self.code = code
        super().__init__(self.message)


class ValidationError(AppError):
    code = "validation_error"


class NotFoundError(AppError):
    code = "not_found"


class ForbiddenError(AppError):
    code = "forbidden"


class ConflictError(AppError):
    code = "conflict"


class AuthenticationError(AppError):
    code = "authentication_error"


class ConfigurationError(AppError):
    code = "configuration_error"


class RateLimitError(AppError):
    code = "rate_limited"

    def __init__(self, message: str = "rate_limited", *, retry_after: int | None = None) -> None:
        self.retry_after = retry_after
        super().__init__(message)


def error_messages(exc: BaseException) -> list[str]:
    if isinstance(exc, AppError):
        return [exc.message]
    return [str(exc) or "request failed"]
