"""Model gateway: schema validation, bounded repair, secret redaction, providers."""

import json

import httpx
import pytest

from coworker_contracts.capabilities import FileChangeSet
from coworker_model_gateway import (
    AzureOpenAIProvider,
    ChatMessage,
    ModelConfigurationError,
    ModelGateway,
    ModelOutputError,
    ModelRequest,
    ProviderResponse,
    ScriptedProvider,
    TransientModelError,
)

from ..conftest import SCENARIO

VALID = json.dumps({"summary": "s", "changes": [{"path": "app/a.py", "action": "create", "content": "x"}]})


class Sequence:
    name = "seq"

    def __init__(self, *texts):
        self.texts = list(texts)
        self.seen = []

    def complete(self, request):
        self.seen.append(request)
        return ProviderResponse(text=self.texts.pop(0), provider="seq", model="m", prompt_tokens=10,
                                completion_tokens=5)


def request(content="hello"):
    return ModelRequest("t.id", "1.0.0", "h" * 64, [ChatMessage("user", content)], "FileChangeSet", {})


def test_valid_output_is_parsed_and_metered():
    result = ModelGateway(Sequence(VALID)).generate(request(), FileChangeSet)
    assert result.parsed.changes[0].path == "app/a.py"
    assert (result.attempts, result.prompt_tokens, result.completion_tokens) == (1, 10, 5)


def test_fenced_json_is_accepted():
    result = ModelGateway(Sequence(f"```json\n{VALID}\n```")).generate(request(), FileChangeSet)
    assert result.parsed.summary == "s"


def test_invalid_output_is_repaired_with_feedback():
    provider = Sequence('{"summary": 1}', VALID)
    result = ModelGateway(provider, schema_repair_attempts=1).generate(request(), FileChangeSet)
    assert result.attempts == 2 and result.warnings
    repair_prompt = provider.seen[1].messages[-1].content
    assert "did not satisfy the required JSON schema" in repair_prompt


def test_still_invalid_output_raises():
    with pytest.raises(ModelOutputError):
        ModelGateway(Sequence("nope", "still nope"), schema_repair_attempts=1).generate(request(), FileChangeSet)


def test_extra_fields_are_rejected():
    payload = json.loads(VALID) | {"unexpected": True}
    with pytest.raises(ModelOutputError):
        ModelGateway(Sequence(json.dumps(payload), json.dumps(payload))).generate(request(), FileChangeSet)


def test_secrets_are_redacted_before_leaving_the_platform():
    provider = Sequence(VALID)
    ModelGateway(provider).generate(request("key AKIAABCDEFGHIJKLMNOP here"), FileChangeSet)
    assert "AKIAABCDEFGHIJKLMNOP" not in provider.seen[0].messages[0].content


def test_scripted_provider_resolves_files_and_reports_missing():
    provider = ScriptedProvider(SCENARIO)
    response = provider.complete(ModelRequest("engineering.implement_task", "1", "h", [], "FileChangeSet", {},
                                              scenario_key="TASK-002"))
    assert "class DataRequest" in response.text and response.provider == "scripted"
    with pytest.raises(ModelConfigurationError):
        provider.complete(ModelRequest("unknown.template", "1", "h", [], "X", {}))


def _azure(handler):
    return AzureOpenAIProvider(endpoint="https://example.invalid", deployment="d", api_key="k",
                               api_version="2024-10-21", timeout_seconds=5, transport=httpx.MockTransport(handler))


def test_azure_provider_success_and_request_shape():
    captured = {}

    def handler(req):
        captured["url"], captured["body"] = str(req.url), json.loads(req.content)
        captured["key"] = req.headers["api-key"]
        return httpx.Response(200, json={"model": "gpt-x", "choices": [{"message": {"content": VALID},
                                                                         "finish_reason": "stop"}],
                                         "usage": {"prompt_tokens": 7, "completion_tokens": 3}})

    response = _azure(handler).complete(request())
    assert response.model == "gpt-x" and response.prompt_tokens == 7
    assert "/openai/deployments/d/chat/completions?api-version=2024-10-21" in captured["url"]
    assert captured["body"]["response_format"]["type"] == "json_schema" and captured["key"] == "k"


@pytest.mark.parametrize("status,error", [(429, TransientModelError), (503, TransientModelError),
                                          (401, ModelConfigurationError)])
def test_azure_provider_error_mapping(status, error):
    with pytest.raises(error):
        _azure(lambda req: httpx.Response(status, json={})).complete(request())
