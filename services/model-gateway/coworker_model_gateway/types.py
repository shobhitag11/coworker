"""Model gateway request/response types and errors."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON text as produced by the model


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None


@dataclass(frozen=True)
class ToolSpec:
    """A function the model may call. ``parameters`` is a JSON Schema object."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ChatTurn:
    """One assistant turn in a tool-using conversation."""

    message: ChatMessage
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    finish_reason: str | None = None


@dataclass(frozen=True)
class ModelRequest:
    """A single structured-generation request.

    ``template_id``/``template_version``/``template_hash`` identify the prompt
    template that produced the messages (recorded for every call, README 5.4).
    ``scenario_key`` is an optional discriminator (e.g. a task key) used by the
    scripted provider to select a recorded response.
    """

    template_id: str
    template_version: str
    template_hash: str
    messages: list[ChatMessage]
    response_schema_name: str
    response_schema: dict[str, Any]
    scenario_key: str | None = None
    max_output_tokens: int = 16000


@dataclass(frozen=True)
class ProviderResponse:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


@dataclass
class GatewayResult:
    parsed: Any
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    attempts: int
    warnings: list[str] = field(default_factory=list)


class ModelProvider(Protocol):
    name: str

    def complete(self, request: ModelRequest) -> ProviderResponse: ...


class ToolCallingProvider(ModelProvider, Protocol):
    def chat(self, messages: list[ChatMessage], tools: list[ToolSpec], max_output_tokens: int) -> ChatTurn: ...


class ModelGatewayError(Exception):
    """Base class for gateway errors."""


class TransientModelError(ModelGatewayError):
    """Retryable failure: timeout, throttling, provider 5xx."""


class ModelOutputError(ModelGatewayError):
    """The model returned output that does not satisfy the required schema."""


class ModelConfigurationError(ModelGatewayError):
    """Misconfiguration such as a missing scripted response; not retryable."""
