"""Placeholder provider used when credentials are missing."""

from __future__ import annotations

from ..types import ChatMessage, ChatTurn, ModelConfigurationError, ModelRequest, ProviderResponse, ToolSpec


class UnconfiguredProvider:
    def __init__(self, name: str, hint: str) -> None:
        self.name = name
        self.hint = hint

    def _fail(self):
        raise ModelConfigurationError(f"model provider '{self.name}' is not configured: {self.hint}")

    def complete(self, request: ModelRequest) -> ProviderResponse:
        self._fail()
        raise AssertionError  # pragma: no cover

    def chat(self, messages: list[ChatMessage], tools: list[ToolSpec], max_output_tokens: int) -> ChatTurn:
        self._fail()
        raise AssertionError  # pragma: no cover
