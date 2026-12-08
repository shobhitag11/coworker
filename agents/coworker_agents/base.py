"""Common agent contract.

Agents are *logical roles* behind one orchestration contract (README 5.3):
they are plain classes that turn typed inputs into typed outputs through the
model gateway. Agents have no database access, no tool access and no side
effects; the orchestrator persists their outputs and performs every tool
action. This is the principal prompt-injection control: even a manipulated
model response can only produce data that is then schema-validated,
policy-checked and reviewed.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Generic, TypeVar

import yaml
from jinja2 import Environment, StrictUndefined
from pydantic import BaseModel

from coworker_model_gateway import ChatMessage, GatewayResult, ModelGateway, ModelRequest, ToolCall, ToolSpec
from coworker_model_gateway.providers.openai import parse_arguments

PACKAGE_ROOT = Path(__file__).resolve().parent
T = TypeVar("T", bound=BaseModel)

_jinja = Environment(undefined=StrictUndefined, autoescape=False, keep_trailing_newline=True)  # noqa: S701  # nosec B701 - prompts are plain text, not HTML


@dataclass(frozen=True)
class PromptTemplate:
    id: str
    version: str
    sha256: str
    body: str

    def render(self, **variables: Any) -> str:
        return _jinja.from_string(self.body).render(**variables)


@lru_cache(maxsize=64)
def load_template(relative_path: str) -> PromptTemplate:
    """Load ``<package>/<relative_path>``; the file starts with YAML front matter
    declaring ``id`` and ``version``."""
    raw = (PACKAGE_ROOT / relative_path).read_text(encoding="utf-8")
    if not raw.startswith("---\n"):
        raise ValueError(f"{relative_path}: missing front matter")
    _, front, body = raw.split("---\n", 2)
    meta = yaml.safe_load(front)
    return PromptTemplate(
        id=meta["id"], version=str(meta["version"]),
        sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(), body=body,
    )


@dataclass
class CallRecord:
    """Metadata about one model call, persisted as an AgentExecution."""

    capability: str
    template_id: str
    template_version: str
    template_hash: str
    status: str  # SUCCEEDED | FAILED
    input_refs: list[dict[str, Any]]
    provider: str = ""
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    error: str | None = None
    warnings: list[str] = field(default_factory=list)


Recorder = Callable[[CallRecord], str]


@dataclass
class AgentResult(Generic[T]):  # noqa: UP046 - Python 3.11 compatible generic
    output: T
    execution_id: str


@dataclass
class AgentTool:
    """A tool offered to the model. The handler is supplied by the orchestrator
    and enforces policy; it returns text shown to the model (errors included)."""

    spec: ToolSpec
    handler: Callable[[dict[str, Any]], str]
    terminal: bool = False


@dataclass
class ToolLoopResult:
    finished: bool
    summary: str
    turns: int
    execution_id: str
    tool_calls: int = 0


MAX_TOOL_RESULT_CHARS = 20_000
KEEP_FULL_RECENT_MESSAGES = 12
IDLE_TURNS_BEFORE_NUDGE = 8
MAX_NUDGES = 2
NUDGE = ("You have spent {n} turns only reading or listing files. You already have enough information: implement the "
         "task now with write_file (several files per turn is fine), then run the build check and call finish.")


def _call_index(messages: list[ChatMessage]) -> dict[str, tuple[str, str | None]]:
    """tool_call_id -> (tool name, path argument)."""
    index: dict[str, tuple[str, str | None]] = {}
    for message in messages:
        for call in message.tool_calls:
            try:
                args = json.loads(call.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            path = args.get("path") if isinstance(args, dict) else None
            index[call.id] = (call.name, path if isinstance(path, str) else None)
    return index


def _shrink_write(call: ToolCall) -> ToolCall:
    """Replace the (large) content of an old write_file call; the file is on disk and can be read again."""
    if call.name != "write_file":
        return call
    try:
        args = json.loads(call.arguments or "{}")
    except json.JSONDecodeError:
        return call
    content = args.get("content") if isinstance(args, dict) else None
    if isinstance(content, str) and len(content) > 300:
        args["content"] = f"[{content.count(chr(10)) + 1} lines written; the file is on disk - read_file shows it]"
        return replace(call, arguments=json.dumps(args))
    return call


def _compact(messages: list[ChatMessage]) -> list[ChatMessage]:
    """Keep long loops bounded without making the model forget what it learned.

    Old file contents the model *read* are kept (it relies on them) unless a later read or write of the same file
    supersedes them; bulky command/listing output and the content of old *writes* are shortened."""
    cutoff = len(messages) - KEEP_FULL_RECENT_MESSAGES
    info = _call_index(messages)
    last_touch: dict[str, int] = {}
    for position, message in enumerate(messages):
        if message.role == "tool":
            name, path = info.get(message.tool_call_id or "", ("", None))
            if path and name in ("read_file", "write_file", "delete_file"):
                last_touch[path] = position
    compacted = []
    for position, message in enumerate(messages):
        if position < cutoff:
            if message.role == "tool":
                name, path = info.get(message.tool_call_id or "", ("", None))
                if name == "read_file" and path and last_touch.get(path, position) > position:
                    message = replace(message, content=f"[superseded: {path} was read or changed again later]")
                elif name in ("run_check", "list_files") and len(message.content) > 400:
                    message = replace(message, content=message.content[:400] + "\n[earlier output truncated]")
            elif message.role == "assistant" and message.tool_calls:
                message = replace(message, tool_calls=tuple(_shrink_write(c) for c in message.tool_calls))
        compacted.append(message)
    return compacted


def to_json(value: Any) -> str:
    """Stable JSON rendering of contracts / plain data for prompts."""
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    elif isinstance(value, list):
        value = [v.model_dump(mode="json") if isinstance(v, BaseModel) else v for v in value]
    return json.dumps(value, indent=2, ensure_ascii=False)


class BaseAgent:
    capability: str = ""
    #: Text describing the team member this agent is acting as; set by the orchestrator per call.
    persona: str = ""

    def __init__(self, gateway: ModelGateway, recorder: Recorder) -> None:
        self.gateway = gateway
        self.recorder = recorder
        self._system = load_template("common/system.md")

    def _call(
        self,
        template_path: str,
        output_model: type[T],
        *,
        variables: dict[str, Any],
        input_refs: list[dict[str, Any]],
        scenario_key: str | None = None,
    ) -> AgentResult[T]:
        template = load_template(template_path)
        schema = output_model.model_json_schema()
        user_prompt = (
            template.render(**variables)
            + f"\n\n## Required output\nRespond with a single JSON object that validates against the "
            f"JSON Schema named `{output_model.__name__}` below. Do not add commentary.\n\n"
            + json.dumps(schema, separators=(",", ":"))
        )
        request = ModelRequest(
            template_id=template.id,
            template_version=template.version,
            template_hash=template.sha256,
            messages=[
                ChatMessage("system", self._system.render(capability=self.capability, tools=False, persona=self.persona)),
                ChatMessage("user", user_prompt),
            ],
            response_schema_name=output_model.__name__,
            response_schema=schema,
            scenario_key=scenario_key,
        )
        record = CallRecord(
            capability=self.capability, template_id=template.id, template_version=template.version,
            template_hash=template.sha256, status="FAILED", input_refs=input_refs,
        )
        try:
            result: GatewayResult = self.gateway.generate(request, output_model)
        except Exception as exc:
            record.error = f"{type(exc).__name__}: {exc}"[:4000]
            self.recorder(record)
            raise
        record.status = "SUCCEEDED"
        record.provider, record.model = result.provider, result.model
        record.prompt_tokens, record.completion_tokens = result.prompt_tokens, result.completion_tokens
        record.latency_ms, record.warnings = result.latency_ms, result.warnings
        execution_id = self.recorder(record)
        return AgentResult(output=result.parsed, execution_id=execution_id)

    def _tool_loop(
        self,
        template_path: str,
        *,
        variables: dict[str, Any],
        tools: list[AgentTool],
        input_refs: list[dict[str, Any]],
        max_turns: int,
        on_thought: Callable[[str], None] | None = None,
        progress_tools: frozenset[str] = frozenset(),
    ) -> ToolLoopResult:
        """Run a tool-using conversation until a terminal tool is called or the
        turn budget is spent. Recorded as one AgentExecution."""
        template = load_template(template_path)
        by_name = {t.spec.name: t for t in tools}
        specs = [t.spec for t in tools]
        messages = [
            ChatMessage("system", self._system.render(capability=self.capability, tools=True, persona=self.persona)),
            ChatMessage("user", template.render(**variables)),
        ]
        record = CallRecord(capability=self.capability, template_id=template.id, template_version=template.version,
                            template_hash=template.sha256, status="FAILED", input_refs=input_refs)
        started = time.monotonic()
        finished, summary, turns, calls = False, "", 0, 0
        idle, nudges, stalled = 0, 0, False
        try:
            while turns < max_turns and not finished and not stalled:
                turns += 1
                turn = self.gateway.chat(_compact(messages), specs)
                record.provider, record.model = turn.provider, turn.model
                record.prompt_tokens += turn.prompt_tokens
                record.completion_tokens += turn.completion_tokens
                messages.append(turn.message)
                if turn.message.content.strip() and on_thought:
                    on_thought(turn.message.content.strip())
                if not turn.message.tool_calls:
                    messages.append(ChatMessage("user", "Continue by calling one of the tools. Call `finish` when "
                                                        "the work is complete and verified."))
                    continue
                if progress_tools:
                    idle = 0 if any(c.name in progress_tools for c in turn.message.tool_calls) else idle + 1
                for call in turn.message.tool_calls:
                    calls += 1
                    tool = by_name.get(call.name)
                    if tool is None:
                        result = f"ERROR: unknown tool '{call.name}'"
                    else:
                        try:
                            result = tool.handler(parse_arguments(call))
                        except Exception as exc:  # tool errors are reported back to the model
                            result = f"ERROR: {type(exc).__name__}: {exc}"
                        if tool.terminal and not result.startswith("ERROR"):
                            finished, summary = True, result
                    messages.append(ChatMessage("tool", result[:MAX_TOOL_RESULT_CHARS], tool_call_id=call.id))
                if progress_tools and idle >= IDLE_TURNS_BEFORE_NUDGE and not finished:
                    nudges += 1
                    if nudges > MAX_NUDGES:
                        stalled = True
                    else:
                        messages.append(ChatMessage("user", NUDGE.format(n=idle)))
                        idle = 0
        except Exception as exc:
            record.error = f"{type(exc).__name__}: {exc}"[:4000]
            record.latency_ms = int((time.monotonic() - started) * 1000)
            self.recorder(record)
            raise
        record.latency_ms = int((time.monotonic() - started) * 1000)
        if finished:
            record.status = "SUCCEEDED"
        elif stalled:
            record.error = "stopped: no progress after repeated reminders (only reading files)"
        else:
            record.error = f"turn budget of {max_turns} exhausted before finish"
        execution_id = self.recorder(record)
        return ToolLoopResult(finished=finished, summary=summary, turns=turns, execution_id=execution_id,
                              tool_calls=calls)
