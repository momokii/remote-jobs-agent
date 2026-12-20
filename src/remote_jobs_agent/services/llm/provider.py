"""LLM provider protocol and response types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

PINNED_MODEL = "deepseek-v4.1-flash"


class LLMError(Exception):
    pass


class LLMConfigError(LLMError):
    pass


class LLMProviderError(LLMError):
    def __init__(self, code: str, *, retryable: bool = False) -> None:
        self.code = code
        self.retryable = retryable
        super().__init__(code)


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class LLMCompletion:
    content: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


@dataclass(frozen=True)
class ProviderHTTPResponse:
    status: int
    headers: dict[str, str]
    body: str


class LLMProvider(Protocol):
    def complete(
        self,
        *,
        messages: list[ChatMessage],
        model: str,
        max_tokens: int,
        timeout_s: float = 20.0,
    ) -> LLMCompletion: ...
