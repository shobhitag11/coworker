"""OpenAI provider request/response handling and the agent tool loop."""

import json

import httpx
import pytest

from coworker_agents import AgentTool, BaseAgent
from coworker_model_gateway import (
    ChatMessage,
    ChatTurn,
    ModelConfigurationError,
    ModelGateway,
    ModelRequest,
    OpenAIProvider,
    ToolCall,
    ToolSpec,
    TransientModelError,
    UnconfiguredProvider,
)


def _provider(handler):
    return OpenAIProvider(api_key="test-key", model="gpt-test", transport=httpx.MockTransport(handler))


def test_structured_request_shape_and_usage():
    seen = {}

    def handler(request):
        seen["body"], seen["auth"] = json.loads(request.content), request.headers["authorization"]
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"model": "gpt-test-2025", "choices": [
            {"message": {"content": '{"a": 1}'}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 9,
                                                                                      "completion_tokens": 2}})

    response = _provider(handler).complete(ModelRequest("t", "1", "h", [ChatMessage("user", "hi")], "Out", {}))
    assert seen["url"] == "https://api.openai.com/v1/chat/completions"
    assert seen["auth"] == "Bearer test-key"
    assert seen["body"]["model"] == "gpt-test" and seen["body"]["response_format"]["type"] == "json_schema"
    assert (response.text, response.model, response.prompt_tokens) == ('{"a": 1}', "gpt-test-2025", 9)


def test_tool_calls_round_trip():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"finish_reason": "tool_calls", "message": {
            "content": None, "tool_calls": [{"id": "c1", "type": "function",
                                             "function": {"name": "read_file", "arguments": '{"path": "a.py"}'}}]}}]})

    history = [ChatMessage("user", "go"),
               ChatMessage("assistant", "", tool_calls=(ToolCall("c0", "list_files", "{}"),)),
               ChatMessage("tool", "a.py", tool_call_id="c0")]
    turn = _provider(handler).chat(history, [ToolSpec("read_file", "Read", {"type": "object"})], 1000)
    assert turn.message.tool_calls == (ToolCall("c1", "read_file", '{"path": "a.py"}'),)
    body = seen["body"]
    assert body["tools"][0]["function"]["name"] == "read_file" and body["tool_choice"] == "required"
    assert body["messages"][1]["tool_calls"][0]["function"]["name"] == "list_files"
    assert body["messages"][2] == {"role": "tool", "content": "a.py", "tool_call_id": "c0"}


@pytest.mark.parametrize("status,error", [(429, TransientModelError), (500, TransientModelError),
                                          (401, ModelConfigurationError), (404, ModelConfigurationError)])
def test_error_mapping(status, error):
    with pytest.raises(error):
        _provider(lambda r: httpx.Response(status, json={})).complete(ModelRequest("t", "1", "h", [], "O", {}))


def test_unconfigured_provider_explains_what_to_set():
    with pytest.raises(ModelConfigurationError, match="COWORKER_OPENAI_API_KEY"):
        ModelGateway(UnconfiguredProvider("openai", "set COWORKER_OPENAI_API_KEY")).chat([], [])


class _Scripted:
    name = "fake"

    def __init__(self, calls):
        self.calls = list(calls)
        self.seen = []

    def chat(self, messages, tools, max_output_tokens):
        self.seen.append(messages)
        name, args = self.calls.pop(0)
        return ChatTurn(ChatMessage("assistant", "thinking", tool_calls=(ToolCall(f"c{len(self.seen)}", name,
                                                                                   json.dumps(args)),)),
                        provider="fake", model="m", prompt_tokens=10, completion_tokens=1)


class _Agent(BaseAgent):
    capability = "engineering"


def _loop(provider, tools, max_turns=10):
    records, thoughts = [], []
    agent = _Agent(ModelGateway(provider, retry_base_seconds=0), lambda r: records.append(r) or "exec-1")
    result = agent._tool_loop("engineering/prompts/fix.md", variables={
        "problem_kind": "x", "evidence": "e", "acceptance_criteria": "a", "coding_standards": "c",
        "allowed_paths": ["backend/app/"]}, tools=tools, input_refs=[], max_turns=max_turns,
        on_thought=thoughts.append)
    return result, records, thoughts


def test_tool_loop_executes_tools_and_finishes():
    written = {}
    tools = [AgentTool(ToolSpec("write_file", "w", {"type": "object"}),
                       lambda a: written.update({a["path"]: a["content"]}) or "ok"),
             AgentTool(ToolSpec("boom", "b", {"type": "object"}), lambda a: 1 / 0),
             AgentTool(ToolSpec("finish", "f", {"type": "object"}), lambda a: a["summary"], terminal=True)]
    provider = _Scripted([("write_file", {"path": "x.py", "content": "1"}), ("boom", {}), ("nope", {}),
                          ("finish", {"summary": "all done"})])
    result, records, thoughts = _loop(provider, tools)
    assert result.finished and result.summary == "all done" and result.turns == 4
    assert written == {"x.py": "1"}
    tool_messages = [m.content for m in provider.seen[-1] if m.role == "tool"]
    assert tool_messages[1].startswith("ERROR: ZeroDivisionError") and "unknown tool" in tool_messages[2]
    assert records[0].status == "SUCCEEDED" and records[0].prompt_tokens == 40
    assert thoughts == ["thinking"] * 4
    assert "Work only through the tools provided" in provider.seen[0][0].content


def test_tool_loop_turn_budget():
    provider = _Scripted([("noop", {})] * 3)
    result, records, _ = _loop(provider, [AgentTool(ToolSpec("noop", "n", {"type": "object"}), lambda a: "ok")],
                               max_turns=3)
    assert not result.finished and records[0].status == "FAILED" and "turn budget" in records[0].error


# --------------------------------------------------------------------------- context compaction and loop guards

from coworker_agents.base import IDLE_TURNS_BEFORE_NUDGE, MAX_NUDGES, _compact  # noqa: E402


def _assistant(call_id, name, **args):
    return ChatMessage("assistant", "", tool_calls=(ToolCall(call_id, name, json.dumps(args)),))


def test_compaction_keeps_what_the_model_read_and_drops_what_is_superseded():
    big = "x" * 5000
    history = [ChatMessage("system", "s"), ChatMessage("user", "u"),
               _assistant("c1", "read_file", path="backend/app/models.py"), ChatMessage("tool", big, tool_call_id="c1"),
               _assistant("c2", "read_file", path="backend/app/main.py"), ChatMessage("tool", big, tool_call_id="c2"),
               _assistant("c3", "write_file", path="backend/app/main.py", content="y" * 4000),
               ChatMessage("tool", "wrote", tool_call_id="c3"),
               _assistant("c4", "run_check", check="build"), ChatMessage("tool", big, tool_call_id="c4"),
               _assistant("c5", "list_files"), ChatMessage("tool", big, tool_call_id="c5")]
    history += [ChatMessage("user", f"filler {i}") for i in range(14)]  # push everything beyond the recent window
    out = _compact(history)
    assert out[3].content == big                                   # still-valid read is kept in full
    assert out[5].content.startswith("[superseded: backend/app/main.py")  # replaced by a later write
    assert "[1 lines written" in out[6].tool_calls[0].arguments and "y" * 100 not in out[6].tool_calls[0].arguments
    assert out[9].content.endswith("[earlier output truncated]") and len(out[9].content) < 500
    assert out[11].content.endswith("[earlier output truncated]")
    assert out[-1].content == "filler 13"


class _Idle:
    name = "fake"

    def __init__(self, turns):
        self.turns, self.seen = turns, []

    def chat(self, messages, tools, max_output_tokens):
        self.seen.append(messages)
        return ChatTurn(ChatMessage("assistant", "", tool_calls=self.turns(len(self.seen))), provider="fake", model="m",
                        prompt_tokens=100, completion_tokens=2)


def _idle_loop(provider, max_turns=100):
    records = []
    agent = _Agent(ModelGateway(provider, retry_base_seconds=0), lambda r: records.append(r) or "exec")
    tools = [AgentTool(ToolSpec("list_files", "l", {"type": "object"}), lambda a: "a.py"),
             AgentTool(ToolSpec("write_file", "w", {"type": "object"}), lambda a: "ok"),
             AgentTool(ToolSpec("finish", "f", {"type": "object"}), lambda a: "done", terminal=True)]
    result = agent._tool_loop("engineering/prompts/fix.md", variables={
        "problem_kind": "x", "evidence": "e", "acceptance_criteria": "a", "coding_standards": "c",
        "allowed_paths": ["backend/app/"]}, tools=tools, input_refs=[], max_turns=max_turns,
        progress_tools=frozenset({"write_file", "finish"}))
    return result, records


def test_a_model_that_only_reads_is_nudged_then_stopped_early():
    provider = _Idle(lambda n: (ToolCall(f"c{n}", "list_files", "{}"),))
    result, records = _idle_loop(provider)
    assert not result.finished and result.turns == IDLE_TURNS_BEFORE_NUDGE * (MAX_NUDGES + 1)  # not the 100-turn budget
    assert records[0].status == "FAILED" and "no progress" in records[0].error
    nudges = [m.content for m in provider.seen[-1] if m.role == "user" and "only reading or listing" in m.content]
    assert len(nudges) == MAX_NUDGES


def test_progress_resets_the_idle_counter_and_parallel_calls_all_run():
    def turns(n):
        if n <= 6:
            return (ToolCall(f"r{n}", "list_files", "{}"),)
        if n == 7:  # two parallel writes in one turn
            return (ToolCall("w1", "write_file", '{"path": "a"}'), ToolCall("w2", "write_file", '{"path": "b"}'))
        if n <= 12:
            return (ToolCall(f"r{n}", "list_files", "{}"),)
        return (ToolCall("fin", "finish", '{"summary": "ok"}'),)

    provider = _Idle(turns)
    result, _ = _idle_loop(provider)
    assert result.finished and result.tool_calls == 14  # 6 + 2 + 5 + finish
    answered = [m.tool_call_id for m in provider.seen[-1] if m.role == "tool"]
    assert "w1" in answered and "w2" in answered
    assert not [m for m in provider.seen[-1] if m.role == "user" and "only reading" in m.content]  # never nudged
