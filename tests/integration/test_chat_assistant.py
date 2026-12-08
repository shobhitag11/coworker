"""The project chat: a person describes a problem, the assistant opens a change and the team fixes the app."""

from __future__ import annotations

import json

from coworker_model_gateway import ChatMessage, ChatTurn, ToolCall

from .test_autonomous_build import USE_CASE
from .test_change_requests import CHANGE


def _script_assistant(provider, steps):
    """Make the model answer the assistant's chat from ``steps`` (tool name + arguments, then a final text)."""
    pipeline_chat = provider.chat

    def chat(messages, tools, max_output_tokens):
        if not messages[0].content.startswith("You are the project assistant"):
            return pipeline_chat(messages, tools, max_output_tokens)
        index = sum(1 for m in messages if m.role == "assistant")
        step = steps[min(index, len(steps) - 1)]
        calls = (ToolCall(id=f"a{index}", name=step[0], arguments=json.dumps(step[1])),) if len(step) == 2 else ()
        text = step[0] if not calls else ""
        return ChatTurn(message=ChatMessage("assistant", text, tool_calls=calls), provider="scripted",
                        model="scripted-chat", prompt_tokens=1, completion_tokens=1)

    provider.chat = chat


def test_chat_investigates_then_opens_a_change_that_the_team_builds(pilot, client, provider):
    pilot.build(USE_CASE)
    _script_assistant(provider, [
        ("list_files", {}),
        ("open_change", {"title": CHANGE["title"], "description": CHANGE["description"], "kind": "enhancement"}),
        ("I opened a fix. The team will build and test it now.",),
    ])
    sent = client.post(pilot.url("/chat"), headers=pilot.po, json={"message": "Urgent requests are hard to find."})
    assert sent.status_code == 200, sent.text

    chat = client.get(pilot.url("/chat"), headers=pilot.po).json()
    assert chat["busy"] is False
    assert [e["role"] for e in chat["entries"]] == ["user", "step", "step", "assistant"]
    assert chat["entries"][1]["content"] == "Looking at the project files"
    answer = chat["entries"][-1]
    assert answer["ticket"]["title"] == CHANGE["title"]

    # The normal pipeline ran: new increment, tests, a new released version.
    project = pilot.project()
    assert project["state"] == "RELEASE_READY" and project["increment"] == 2
    detail = client.get(pilot.url(f"/tickets/{answer['ticket']['key']}"), headers=pilot.po).json()
    assert detail["status"] == "DONE"


def test_chat_answers_questions_without_changing_anything(pilot, client, provider):
    pilot.build(USE_CASE)
    _script_assistant(provider, [("Requests are saved when a data owner submits the form.",)])
    client.post(pilot.url("/chat"), headers=pilot.po, json={"message": "How are requests saved?"})
    chat = client.get(pilot.url("/chat"), headers=pilot.po).json()
    assert [e["role"] for e in chat["entries"]] == ["user", "assistant"] and chat["entries"][-1]["ticket"] is None
    assert pilot.project()["increment"] == 1


def test_chat_reports_model_trouble_instead_of_hanging(pilot, client, provider):
    pilot.build(USE_CASE)

    def broken(messages, tools, max_output_tokens):
        raise RuntimeError("model unavailable")

    provider.chat = broken
    client.post(pilot.url("/chat"), headers=pilot.po, json={"message": "Hello"})
    chat = client.get(pilot.url("/chat"), headers=pilot.po).json()
    assert chat["entries"][-1]["role"] == "assistant" and "could not answer" in chat["entries"][-1]["content"]
    assert chat["busy"] is False
