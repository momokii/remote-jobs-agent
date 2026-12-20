"""OpenCode Go chat-completions provider with pinned model."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from urllib.parse import urlsplit

from remote_jobs_agent.services.llm.provider import (
    PINNED_MODEL,
    ChatMessage,
    LLMCompletion,
    LLMConfigError,
    LLMProviderError,
    ProviderHTTPResponse,
)

Transport = Callable[[str, dict[str, str], bytes, float], ProviderHTTPResponse]


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


def _default_transport(
    url: str, headers: dict[str, str], body: bytes, timeout: float
) -> ProviderHTTPResponse:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(_NoRedirectHandler)
    try:
        with opener.open(request, timeout=timeout) as response:
            payload = response.read(1024 * 1024 + 1).decode("utf-8", errors="replace")
            if len(payload) > 1024 * 1024:
                raise LLMProviderError("response_too_large")
            return ProviderHTTPResponse(
                status=int(response.status),
                headers={k.lower(): v for k, v in response.headers.items()},
                body=payload,
            )
    except urllib.error.HTTPError as exc:
        payload = exc.read(1024 * 1024).decode("utf-8", errors="replace")
        return ProviderHTTPResponse(
            status=int(exc.code),
            headers={k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])},
            body=payload,
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMProviderError("network_error", retryable=True) from exc


class OpenCodeGoProvider:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str = PINNED_MODEL,
        transport: Transport | None = None,
        session_id: str | None = None,
    ) -> None:
        if model != PINNED_MODEL:
            raise LLMConfigError("model must be deepseek-v4.1-flash")
        if not base_url or not api_key:
            raise LLMConfigError("OpenCode Go base URL and API key are required")
        parsed = urlsplit(base_url.strip())
        allow_insecure = os.environ.get("RJA_LLM_ALLOW_INSECURE_HTTP") == "1"
        if parsed.scheme != "https" and not (
            allow_insecure
            and parsed.scheme == "http"
            and parsed.hostname in {"127.0.0.1", "localhost"}
        ):
            raise LLMConfigError("OpenCode Go base URL must be https")
        if not parsed.netloc:
            raise LLMConfigError("OpenCode Go base URL is invalid")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.session_id = session_id or f"rja-{uuid.uuid4()}"
        self._transport = transport or _default_transport

    def complete(
        self,
        *,
        messages: list[ChatMessage],
        model: str,
        max_tokens: int,
        timeout_s: float = 20.0,
    ) -> LLMCompletion:
        if model != PINNED_MODEL or model != self.model:
            raise LLMConfigError("model must be deepseek-v4.1-flash")
        if not 1 <= max_tokens <= 4000:
            raise LLMConfigError("max_tokens must be between 1 and 4000")
        url = f"{self.base_url}/chat/completions"
        body = json.dumps(
            {
                "model": self.model,
                "messages": [{"role": m.role, "content": m.content} for m in messages],
                "max_tokens": max_tokens,
                "temperature": 0,
            }
        ).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "remote-jobs-agent/0.1 (web; read-only)",
            "x-opencode-session": self.session_id,
        }
        response = None
        for attempt in range(2):
            try:
                response = self._transport(url, headers, body, timeout_s)
            except LLMProviderError as exc:
                if attempt == 0 and exc.retryable:
                    continue
                raise
            if attempt == 0 and response.status in {429, 500, 502, 503, 504}:
                retry_after = 0.0
                raw_retry = response.headers.get("retry-after") or response.headers.get(
                    "Retry-After"
                )
                if raw_retry:
                    try:
                        retry_after = min(5.0, max(0.0, float(raw_retry)))
                    except ValueError:
                        retry_after = 0.0
                if retry_after:
                    time.sleep(retry_after)
                continue
            break
        if response is None:
            raise LLMProviderError("no_response", retryable=True)
        if response.status != 200:
            code = f"http_{response.status}"
            raise LLMProviderError(code, retryable=response.status in {429, 500, 502, 503, 504})
        try:
            payload = json.loads(response.body)
            choices = payload["choices"]
            content = choices[0]["message"]["content"]
            if not isinstance(content, str):
                raise ValueError("content not string")
            usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
            prompt_tokens = usage.get("prompt_tokens")
            completion_tokens = usage.get("completion_tokens")
            return LLMCompletion(
                content=content,
                model=self.model,
                prompt_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
                completion_tokens=(
                    completion_tokens if isinstance(completion_tokens, int) else None
                ),
            )
        except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise LLMProviderError("invalid_response") from exc
