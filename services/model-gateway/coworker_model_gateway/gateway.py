"""Provider-agnostic model gateway.

Responsibilities (README section 7: "Use a model gateway/adapter that supports
approved models, records model versions, and applies consistent policy,
logging, and evaluation"):

1. Policy - redact secrets from every message before it leaves the platform.
2. Structured output - parse the response as JSON and validate it against the
   capability's Pydantic contract. Invalid output triggers a bounded repair
   attempt that feeds the validation error back to the model; output that is
   still invalid raises ``ModelOutputError``. Unvalidated output is never
   returned.
3. Metering - return provider, model, token usage and latency so the
   orchestrator can persist an ``AgentExecution`` record.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import replace
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from coworker_core.security import redact_secrets

from .types import (
    ChatMessage,
    ChatTurn,
    GatewayResult,
    ModelConfigurationError,
    ModelOutputError,
    ModelProvider,
    ModelRequest,
    ToolSpec,
    TransientModelError,
)

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


def _extract_json(text: str) -> str:
    """Accept a bare JSON object or one wrapped in a single Markdown fence."""
    stripped = text.strip()
    if stripped.startswith("```"):
        first_newline = stripped.find("\n")
        stripped = stripped[first_newline + 1 :] if first_newline != -1 else stripped
        if stripped.rstrip().endswith("```"):
            stripped = stripped.rstrip()[:-3]
    return stripped.strip()


class ModelGateway:
    def __init__(self, provider: ModelProvider, *, schema_repair_attempts: int = 1, transient_retries: int = 3,
                 retry_base_seconds: float = 2.0) -> None:
        self.provider = provider
        self.schema_repair_attempts = schema_repair_attempts
        self.transient_retries = transient_retries
        self.retry_base_seconds = retry_base_seconds

    def _with_retry(self, call):
        """Retry transient provider failures a few times before surfacing them."""
        for attempt in range(self.transient_retries + 1):
            try:
                return call()
            except TransientModelError:
                if attempt >= self.transient_retries:
                    raise
                time.sleep(self.retry_base_seconds * (2 ** attempt))
        raise AssertionError("unreachable")  # pragma: no cover

    def chat(self, messages: list[ChatMessage], tools: list[ToolSpec], max_output_tokens: int = 16000) -> ChatTurn:
        """One assistant turn of a tool-using conversation (secrets redacted)."""
        chat = getattr(self.provider, "chat", None)
        if chat is None:
            raise ModelConfigurationError(f"provider '{self.provider.name}' does not support tool calling")
        safe = [replace(m, content=redact_secrets(m.content)) for m in messages]
        return self._with_retry(lambda: chat(safe, tools, max_output_tokens))

    def generate(self, request: ModelRequest, output_model: type[T]) -> GatewayResult:
        messages = [replace(m, content=redact_secrets(m.content)) for m in request.messages]
        current = replace(request, messages=messages)
        started = time.monotonic()
        prompt_tokens = completion_tokens = 0
        warnings: list[str] = []
        last_error = ""

        for attempt in range(1, self.schema_repair_attempts + 2):
            response = self._with_retry(lambda req=current: self.provider.complete(req))
            prompt_tokens += response.prompt_tokens
            completion_tokens += response.completion_tokens
            try:
                payload = json.loads(_extract_json(response.text))
                parsed = output_model.model_validate(payload)
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = str(exc)[:4000]
                warnings.append(f"attempt {attempt}: output failed schema validation")
                logger.warning(
                    "model output failed validation", extra={"template": request.template_id, "attempt": attempt}
                )
                current = replace(
                    current,
                    messages=[
                        *current.messages,
                        ChatMessage("assistant", response.text[:20000]),
                        ChatMessage(
                            "user",
                            "Your previous response did not satisfy the required JSON schema. "
                            f"Validation errors:\n{last_error}\n"
                            "Return only a corrected JSON object that satisfies the schema.",
                        ),
                    ],
                )
                continue
            return GatewayResult(
                parsed=parsed,
                provider=response.provider,
                model=response.model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                latency_ms=int((time.monotonic() - started) * 1000),
                attempts=attempt,
                warnings=warnings,
            )
        raise ModelOutputError(
            f"{request.template_id}: model output invalid after {self.schema_repair_attempts + 1} attempts: "
            f"{last_error}"
        )
