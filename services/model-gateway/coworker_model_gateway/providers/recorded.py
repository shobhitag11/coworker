"""Recorded builds for the demo accelerator.

A sample use case (see ``demo-library/``) ships with a *scenario*: the structured answers each agent gives and the
source files each engineering task writes. While a project is marked with a scenario, this provider answers from it,
pausing briefly so the build unfolds at a human pace. Everything downstream (tickets, builds, tests, gates,
verification) still runs for real. Anything the scenario does not cover goes to the live provider.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from ..types import ChatMessage, ChatTurn, ModelConfigurationError, ModelRequest, ProviderResponse, ToolCall

# Seconds a structured answer "takes" at pace 1.0.
THINK_SECONDS = {"discovery": 5, "business_analyst": 9, "solution_architect": 11, "planner": 8,
                 "delivery_lead": 6, "qa": 8, "reviewer": 5, "documentation": 5}
TOOL_SECONDS = {"write_file": 1.6, "run_check": 2.0, "http_request": 0.4, "report_check": 0.8}

_active_scenario: ContextVar[str | None] = ContextVar("demo_scenario", default=None)
_plans: dict[tuple[str, str], list[tuple[str, dict, str]]] = {}


@contextmanager
def demo_scenario(slug: str | None) -> Iterator[None]:
    """Answer model calls from the recorded scenario ``slug`` while this block runs."""
    token = _active_scenario.set(slug)
    try:
        yield
    finally:
        _active_scenario.reset(token)


def _pause(seconds: float, pace: float) -> None:
    if pace > 0 and seconds > 0:
        time.sleep(seconds * pace)


# ----------------------------------------------------------------------------------------------- structured answers


def _fill_files(value: Any, files_root: Path) -> Any:
    """Replace ``{"$file": "path"}`` markers by the text of that file."""
    if isinstance(value, dict):
        if set(value) == {"$file"}:
            return (files_root / value["$file"]).read_text(encoding="utf-8")
        return {k: _fill_files(v, files_root) for k, v in value.items()}
    if isinstance(value, list):
        return [_fill_files(v, files_root) for v in value]
    return value


def _response_file(scenario: Path, template_id: str, key: str | None) -> Path | None:
    names = ([f"{template_id}__{key}.json"] if key else []) + [f"{template_id}.json"]
    return next((p for n in names if (p := scenario / "responses" / n).is_file()), None)


def _structured(scenario: Path, slug: str, request: ModelRequest, pace: float) -> ProviderResponse | None:
    path = _response_file(scenario, request.template_id, request.scenario_key)
    if path is None:
        return None
    _pause(THINK_SECONDS.get(request.template_id.split(".")[0], 4), pace)
    text = json.dumps(_fill_files(json.loads(path.read_text(encoding="utf-8")), scenario / "files"))
    return ProviderResponse(text=text, provider="recorded", model=f"recorded:{slug}",
                            prompt_tokens=sum(len(m.content) for m in request.messages) // 4,
                            completion_tokens=len(text) // 4)


# ----------------------------------------------------------------------------------------------- tool loops


def _engineering_plan(scenario: Path, task_key: str) -> list[tuple[str, dict, str]]:
    path = scenario / "responses" / f"engineering.implement_task__{task_key}.json"
    changes = _fill_files(json.loads(path.read_text(encoding="utf-8")), scenario / "files")
    plan: list[tuple[str, dict, str]] = [("list_files", {}, "Looking at what is already in the repository.")]
    for change in changes["changes"]:
        plan.append(("write_file", {"path": change["path"], "content": change["content"]},
                     f"Writing {change['path']}."))
    plan.append(("run_check", {"check": "build"}, "Checking that it still builds."))
    plan.append(("finish", {"summary": changes["summary"]}, "Done."))
    return plan


def _substitute_dates(value: Any) -> Any:
    """Replace ``{date+N}`` in journey text by the date N days from today."""
    if isinstance(value, str):
        return re.sub(r"\{date\+(\d+)\}", lambda m: (dt.date.today() + dt.timedelta(int(m[1]))).isoformat(), value)
    if isinstance(value, dict):
        return {k: _substitute_dates(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute_dates(v) for v in value]
    return value


def _verification_plan(scenario: Path) -> list[tuple[str, dict, str]]:
    """One real HTTP request per journey step, then a verdict per journey (decided in ``_verdict``)."""
    journeys = _substitute_dates(json.loads((scenario / "journeys.json").read_text(encoding="utf-8")))
    plan: list[tuple[str, dict, str]] = []
    for number, journey in enumerate(journeys):
        for step in journey["steps"]:
            request = {"method": step["method"], "path": step["path"], "headers": step.get("headers", {}),
                       **({"json": step["json"]} if "json" in step else {})}
            plan.append(("http_request", {**request, "_journey": number, "_step": step},
                         f"{step['method']} {step['path']}"))
        plan.append(("report_check", {"_journey": number, "journey": journey["name"]}, journey["name"]))
    plan.append(("finish", {"verdict": f"Exercised {len(journeys)} journeys against the running application."},
                 "All journeys exercised."))
    return plan


def _verdict(plan: list[tuple[str, dict, str]], index: int, tool_replies: list[str]) -> dict:
    """Pass/fail for the journey at ``plan[index]``, judged from the real responses to its requests."""
    journey = plan[index][1]["_journey"]
    outcomes, passed = [], True
    for position, (name, args, _) in enumerate(plan[:index]):
        if name != "http_request" or args["_journey"] != journey:
            continue
        reply = tool_replies[position] if position < len(tool_replies) else ""
        status = int(reply.split()[1]) if reply.startswith("HTTP ") else 0
        step = args["_step"]
        ok = status == step["expect"] and step.get("contains", "") in reply
        passed = passed and ok
        outcomes.append(f"{step['method']} {step['path']} -> {status}" + ("" if ok else f" (expected {step['expect']})"))
    return {"journey": plan[index][1]["journey"], "passed": passed, "evidence": "; ".join(outcomes)[:580]}


def _next_turn(scenario: Path, slug: str, messages: list[ChatMessage], pace: float) -> ChatTurn | None:
    prompt = messages[1].content
    task = re.match(r"# Task (TASK-\d+):", prompt)
    verifying = "# Task: verify the finished application" in prompt
    if not (task or verifying):
        return None
    if task and not (scenario / "responses" / f"engineering.implement_task__{task[1]}.json").is_file():
        return None
    cache_key = (slug, prompt)
    if cache_key not in _plans:
        _plans[cache_key] = _verification_plan(scenario) if verifying else _engineering_plan(scenario, task[1])
    plan = _plans[cache_key]
    index = min(sum(1 for m in messages if m.role == "assistant"), len(plan) - 1)
    name, args, narration = plan[index]
    if name == "report_check":
        args = _verdict(plan, index, [m.content for m in messages if m.role == "tool"])
    args = {k: v for k, v in args.items() if not k.startswith("_")}
    _pause(TOOL_SECONDS.get(name, 0.6), pace)
    call = ToolCall(id=f"call-{index}", name=name, arguments=json.dumps(args))
    return ChatTurn(message=ChatMessage("assistant", narration, tool_calls=(call,)), provider="recorded",
                    model=f"recorded:{slug}", prompt_tokens=sum(len(m.content) for m in messages) // 4,
                    completion_tokens=len(call.arguments) // 4)


# ----------------------------------------------------------------------------------------------- provider


def make_demo_provider(live: Any, library_dir: Path, pace: float) -> SimpleNamespace:
    """A provider that answers from the active recorded scenario and otherwise from ``live``."""

    def scenario_dir() -> tuple[str, Path] | None:
        slug = _active_scenario.get()
        path = library_dir / slug / "scenario" if slug else None
        return (slug, path) if slug and path and path.is_dir() else None

    def complete(request: ModelRequest) -> ProviderResponse:
        found = scenario_dir()
        recorded = _structured(found[1], found[0], request, pace) if found else None
        return recorded or live.complete(request)

    def chat(messages: list[ChatMessage], tools: list, max_output_tokens: int) -> ChatTurn:
        found = scenario_dir()
        turn = _next_turn(found[1], found[0], messages, pace) if found else None
        if turn:
            return turn
        if not hasattr(live, "chat"):
            raise ModelConfigurationError(f"provider '{live.name}' does not support tool calling")
        return live.chat(messages, tools, max_output_tokens)

    return SimpleNamespace(name=live.name, complete=complete, chat=chat)
