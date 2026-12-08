"""Versioned artefact store and derived trace links."""

import json

from sqlalchemy import select

from coworker_contracts.enums import ActorType, ArtefactStatus
from coworker_core.db import Project, TraceLink, User
from coworker_orchestrator import artefact_store as store

from ..conftest import SCENARIO


def _project(session):
    user = User(email="u@example.test", display_name="U")
    session.add(user)
    session.flush()
    project = Project(key="DATA-001", name="n", problem_statement="p" * 30, created_by=user.id)
    session.add(project)
    session.flush()
    return project


def _ba():
    return json.loads((SCENARIO / "responses" / "business_analyst.generate.json").read_text())


def test_versions_are_immutable_and_idempotent(services):
    session = services.session_factory()
    project = _project(session)
    story = _ba()["stories"][0]
    kwargs = dict(project_id=project.id, type_="UserStory", created_by_type=ActorType.AGENT, created_by="ba",
                  owner="ba")
    artefact, changed = store.upsert_artefact(session, content=story, **kwargs)
    assert changed and artefact.current_version == 1
    _, changed = store.upsert_artefact(session, content=story, **kwargs)
    assert not changed and artefact.current_version == 1
    artefact, changed = store.upsert_artefact(session, content={**story, "title": "New"}, **kwargs)
    assert changed and artefact.current_version == 2 and artefact.status == ArtefactStatus.GENERATED
    assert [v.content["title"] for v in artefact.versions] == [story["title"], "New"]


def test_supersede_and_revive(services):
    session = services.session_factory()
    project = _project(session)
    stories = _ba()["stories"][:2]
    for story in stories:
        store.upsert_artefact(session, project_id=project.id, type_="UserStory", content=story,
                              created_by_type=ActorType.AGENT, created_by="ba", owner="ba")
    assert store.supersede_missing(session, project.id, "UserStory", ["US-001"], "o") == ["US-002"]
    assert [a.key for a in store.list_artefacts(session, project.id, ["UserStory"])] == ["US-001"]
    store.upsert_artefact(session, project_id=project.id, type_="UserStory", content=stories[1],
                          created_by_type=ActorType.AGENT, created_by="ba", owner="ba")
    assert len(store.list_artefacts(session, project.id, ["UserStory"])) == 2


def test_trace_links_follow_reference_fields(services):
    session = services.session_factory()
    project = _project(session)
    package = _ba()
    brief = json.loads((SCENARIO / "responses" / "discovery.refine.json").read_text())["brief"]
    store.upsert_artefact(session, project_id=project.id, type_="UseCaseBrief", content=brief,
                          created_by_type=ActorType.AGENT, created_by="d", owner="d")
    for type_, items in (("Requirement", package["requirements"]), ("Epic", package["epics"]),
                         ("Feature", package["features"]), ("UserStory", package["stories"]),
                         ("AcceptanceCriterion", package["acceptance_criteria"])):
        for item in items:
            store.upsert_artefact(session, project_id=project.id, type_=type_, content=item,
                                  created_by_type=ActorType.AGENT, created_by="ba", owner="ba")
    count = store.rebuild_trace_links(session, project.id)
    assert count > 0
    us1 = store.get_artefact(session, project.id, "UserStory", "US-001")
    targets = {(link.relation, link.target_artefact_id) for link in session.scalars(
        select(TraceLink).where(TraceLink.source_artefact_id == us1.id))}
    req1 = store.get_artefact(session, project.id, "Requirement", "REQ-001")
    feat1 = store.get_artefact(session, project.id, "Feature", "FEAT-001")
    assert ("requirement_refs", req1.id) in targets and ("feature_ref", feat1.id) in targets
    brief_artefact = store.get_artefact(session, project.id, "UseCaseBrief", "BRIEF-001")
    req_links = {link.target_artefact_id for link in session.scalars(
        select(TraceLink).where(TraceLink.source_artefact_id == req1.id))}
    assert brief_artefact.id in req_links  # objective refs trace to the brief
    assert store.next_key(session, project.id, "UserStory", "US") == "US-011"
