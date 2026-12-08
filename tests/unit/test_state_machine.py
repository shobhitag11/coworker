"""Lifecycle state machine (README section 6)."""

import pytest

from coworker_contracts.enums import ProjectState as S
from coworker_core.db import Project
from coworker_orchestrator.state_machine import TRANSITIONS, InvalidTransition, allowed_targets, transition


class _Session:
    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)


def _project(state, previous=None):
    return Project(id="p1", key="DATA-001", name="n", problem_statement="p" * 20, state=state.value,
                   previous_state=previous.value if previous else None, created_by="u")


def test_every_state_is_defined():
    assert set(TRANSITIONS) == set(S)


def test_cancelled_is_final_and_a_released_project_can_be_reopened_by_a_change():
    assert TRANSITIONS[S.CANCELLED] == set()
    assert TRANSITIONS[S.CLOSED] == {S.PLANNING} and S.PLANNING in TRANSITIONS[S.RELEASE_READY]


@pytest.mark.parametrize("current,target", [
    (S.DRAFT, S.QA), (S.DISCOVERY, S.RELEASE_READY), (S.REQUIREMENTS_REVIEW, S.DEVELOPMENT),
    (S.CLOSED, S.DRAFT),
])
def test_invalid_transitions_are_rejected(current, target):
    with pytest.raises(InvalidTransition):
        transition(_Session(), _project(current), target, actor_type="user", actor_id="u")


def test_happy_path_sequence_is_allowed():
    project = _project(S.DRAFT)
    session = _Session()
    for target in (S.DISCOVERY, S.REQUIREMENTS_REVIEW, S.REQUIREMENTS_APPROVED, S.ARCHITECTURE_REVIEW,
                   S.ARCHITECTURE_APPROVED, S.PLANNING, S.DEVELOPMENT, S.QA, S.RELEASE_REVIEW, S.RELEASE_READY,
                   S.CLOSED):
        transition(session, project, target, actor_type="system", actor_id="o")
    assert project.state == S.CLOSED
    assert len(session.added) == 11  # one audit event per transition


def test_released_project_can_start_a_new_delivery_increment():
    project = _project(S.RELEASE_READY)
    transition(_Session(), project, S.DEVELOPMENT, actor_type="user", actor_id="u", reason="Change request")
    assert project.state == S.DEVELOPMENT


def test_exception_states_remember_where_to_return():
    project = _project(S.ARCHITECTURE_APPROVED)
    transition(_Session(), project, S.FAILED, actor_type="system", actor_id="o", reason="boom")
    assert project.previous_state == S.ARCHITECTURE_APPROVED and project.status_reason == "boom"
    assert S.ARCHITECTURE_APPROVED in allowed_targets(project)
    transition(_Session(), project, S.ARCHITECTURE_APPROVED, actor_type="user", actor_id="u")
    assert project.previous_state is None and project.status_reason is None


def test_failed_revision_returns_to_changes_requested():
    project = _project(S.CHANGES_REQUESTED, previous=S.REQUIREMENTS_REVIEW)
    project.pending_revision_gate = "REQUIREMENTS_BASELINE"
    transition(_Session(), project, S.FAILED, actor_type="system", actor_id="o")
    assert project.previous_state == S.CHANGES_REQUESTED
    assert project.pending_revision_gate == "REQUIREMENTS_BASELINE"
    assert S.CHANGES_REQUESTED in allowed_targets(project)
