"""Azure OpenAI chat-completions adapter (README section 7 candidate).

Uses the REST API directly so the platform has no hard dependency on a vendor
SDK. Structured output is requested with ``response_format = json_schema``;
the gateway still validates the result against the Pydantic contract.
"""

from __future__ import annotations

import httpx

from ..types import (
    ModelConfigurationError,
    ModelGatewayError,
    ModelRequest,
    ProviderResponse,
    TransientModelError,
)


class AzureOpenAIProvider:
    name = "azure_openai"

    def __init__(
        self,
        *,
        endpoint: str,
        deployment: str,
        api_key: str,
        api_version: str,
        timeout_seconds: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._url = (
            f"{endpoint.rstrip('/')}/openai/deployments/{deployment}/chat/completions"
            f"?api-version={api_version}"
        )
        self._deployment = deployment
        self._client = httpx.Client(
            timeout=timeout_seconds,
            headers={"api-key": api_key, "content-type": "application/json"},
            transport=transport,
        )

    def complete(self, request: ModelRequest) -> ProviderResponse:
        body = {
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "max_completion_tokens": request.max_output_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": request.response_schema_name,
                    "schema": request.response_schema,
                    "strict": False,
                },
            },
        }
        try:
            response = self._client.post(self._url, json=body)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise TransientModelError(f"azure_openai transport error: {exc}") from exc

        if response.status_code in (408, 429) or response.status_code >= 500:
            raise TransientModelError(f"azure_openai returned HTTP {response.status_code}")
        if response.status_code in (401, 403, 404):
            raise ModelConfigurationError(f"azure_openai returned HTTP {response.status_code}; check configuration")
        if response.status_code >= 400:
            raise ModelGatewayError(f"azure_openai returned HTTP {response.status_code}: {response.text[:500]}")

        data = response.json()
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelGatewayError("azure_openai response missing choices[0].message.content") from exc
        if choice.get("finish_reason") == "content_filter":
            raise ModelGatewayError("azure_openai response blocked by content filter")
        usage = data.get("usage") or {}
        return ProviderResponse(
            text=text,
            provider=self.name,
            model=data.get("model") or self._deployment,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
        )
