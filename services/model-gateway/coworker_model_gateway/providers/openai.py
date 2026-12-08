"""OpenAI chat-completions provider (structured output and tool calling).

Uses the REST API directly (no SDK dependency). Structured output is
requested with ``response_format = json_schema``; tool-using conversations
use ``tools`` with function definitions. Responses are still validated by the
gateway. 408/429/5xx and transport errors are transient (retried by the
orchestrator); authentication and not-found errors are configuration errors.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from ..types import (
    ChatMessage,
    ChatTurn,
    ModelConfigurationError,
    ModelGatewayError,
    ModelRequest,
    ProviderResponse,
    ToolCall,
    ToolSpec,
    TransientModelError,
)


def _message_payload(message: ChatMessage) -> dict[str, Any]:
    payload: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.tool_calls:
        payload["tool_calls"] = [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}
            for c in message.tool_calls
        ]
    if message.tool_call_id:
        payload["tool_call_id"] = message.tool_call_id
    return payload


class OpenAIProvider:
    name = "openai"

    def __init__(self, *, api_key: str, model: str, base_url: str = "https://api.openai.com/v1",
                 timeout_seconds: float = 180.0, transport: httpx.BaseTransport | None = None) -> None:
        self.model = model
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._client = httpx.Client(
            timeout=timeout_seconds,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            transport=transport,
        )

    def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self._client.post(self._url, json=body)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise TransientModelError(f"openai transport error: {exc}") from exc
        if response.status_code in (408, 409, 429) or response.status_code >= 500:
            raise TransientModelError(f"openai returned HTTP {response.status_code}: {response.text[:300]}")
        if response.status_code in (401, 403, 404):
            raise ModelConfigurationError(
                f"openai returned HTTP {response.status_code}; check COWORKER_OPENAI_API_KEY and "
                f"COWORKER_OPENAI_MODEL: {response.text[:300]}")
        if response.status_code >= 400:
            raise ModelGatewayError(f"openai returned HTTP {response.status_code}: {response.text[:500]}")
        return response.json()

    @staticmethod
    def _choice(data: dict[str, Any]) -> dict[str, Any]:
        try:
            choice = data["choices"][0]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelGatewayError("openai response has no choices") from exc
        if choice.get("finish_reason") == "content_filter":
            raise ModelGatewayError("openai response blocked by content filter")
        return choice

    def complete(self, request: ModelRequest) -> ProviderResponse:
        data = self._post({
            "model": self.model,
            "messages": [_message_payload(m) for m in request.messages],
            "max_completion_tokens": request.max_output_tokens,
            "response_format": {"type": "json_schema", "json_schema": {
                "name": request.response_schema_name, "schema": request.response_schema, "strict": False}},
        })
        choice = self._choice(data)
        usage = data.get("usage") or {}
        return ProviderResponse(text=choice["message"].get("content") or "", provider=self.name,
                                model=data.get("model") or self.model,
                                prompt_tokens=int(usage.get("prompt_tokens", 0)),
                                completion_tokens=int(usage.get("completion_tokens", 0)))

    def chat(self, messages: list[ChatMessage], tools: list[ToolSpec], max_output_tokens: int) -> ChatTurn:
        data = self._post({
            "model": self.model,
            "messages": [_message_payload(m) for m in messages],
            "max_completion_tokens": max_output_tokens,
            "tools": [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                         "parameters": t.parameters}} for t in tools],
            "tool_choice": "required",
            "parallel_tool_calls": True,
        })
        choice = self._choice(data)
        raw = choice["message"]
        calls = tuple(ToolCall(id=c["id"], name=c["function"]["name"], arguments=c["function"].get("arguments") or "{}")
                      for c in raw.get("tool_calls") or [] if c.get("type") == "function")
        usage = data.get("usage") or {}
        return ChatTurn(
            message=ChatMessage("assistant", raw.get("content") or "", tool_calls=calls),
            provider=self.name, model=data.get("model") or self.model,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            finish_reason=choice.get("finish_reason"),
        )


def parse_arguments(call: ToolCall) -> dict[str, Any]:
    try:
        value = json.loads(call.arguments or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"arguments for {call.name} are not valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"arguments for {call.name} must be a JSON object")
    return value
