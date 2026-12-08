"""Artefact browsing, versions, traceability links, human edits and
rendered document views."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from coworker_contracts.artefacts import ARTEFACT_MODELS, SYSTEM_OWNED_TYPES
from coworker_contracts.enums import ArtefactType
from coworker_core.db import Artefact, ArtefactVersion, TraceLink
from coworker_core.object_store import InvalidObjectKey
from coworker_orchestrator import artefact_store as store
from coworker_orchestrator import commands, jobs
from coworker_orchestrator.approval_matrix import GATES
from coworker_orchestrator.context import Services
from coworker_orchestrator.diagrams import normalise_mermaid
from coworker_orchestrator.rendering import render

from ..deps import ProjectAccess, get_services, get_session, project_access
from ..schemas import ArtefactDetail, ArtefactEdit, ArtefactSummary, TraceLinkOut, VersionOut

router = APIRouter(prefix="/api/projects/{project_id}", tags=["artefacts"])
A = ArtefactType


def _title(type_: str, content: dict) -> str | None:
    for field in ("title", "name", "statement", "summary", "question"):
        if isinstance(content.get(field), str):
            return content[field][:160]
    if type_ == "TestExecution":
        return f"{content.get('passed', 0)} passed / {content.get('failed', 0)} failed"
    if type_ == "DataModel":
        return ", ".join(e["name"] for e in content.get("entities", []))[:160]
    if type_ == "ApiSpecification":
        return f"{len(content.get('endpoints', []))} endpoints"
    return None


def _editable(session: Session, access: ProjectAccess, artefact: Artefact) -> bool:
    if artefact.type in SYSTEM_OWNED_TYPES:
        return False
    gate = next((g for g in commands.EDITABLE_GATES if artefact.type in GATES[g].artefact_types), None)
    return bool(gate and access.project.state == GATES[gate].review_state.value
                and jobs.active_job(session, access.project.id) is None)


@router.get("/artefacts", response_model=list[ArtefactSummary])
def list_artefacts(
    type: list[str] | None = Query(default=None),  # noqa: A002 - query parameter name
    include_superseded: bool = False,
    access: ProjectAccess = Depends(project_access),
    session: Session = Depends(get_session),
) -> list[ArtefactSummary]:
    types = type or list(ARTEFACT_MODELS)
    unknown = set(types) - set(ARTEFACT_MODELS)
    if unknown:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"unknown artefact type(s): {sorted(unknown)}")
    result = []
    for artefact in store.list_artefacts(session, access.project.id, types, include_superseded=include_superseded):
        summary = ArtefactSummary.model_validate(artefact)
        summary.title = _title(artefact.type, store.current_version(session, artefact).content)
        result.append(summary)
    return result


def _get(session: Session, access: ProjectAccess, artefact_id: str) -> Artefact:
    artefact = session.get(Artefact, artefact_id)
    if artefact is None or artefact.project_id != access.project.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "artefact not found")
    return artefact


def _links(session: Session, artefact: Artefact) -> tuple[list[TraceLinkOut], list[TraceLinkOut]]:
    other = aliased(Artefact)
    outgoing = session.execute(select(TraceLink.relation, other).join(other, other.id == TraceLink.target_artefact_id)
                               .where(TraceLink.source_artefact_id == artefact.id)).all()
    incoming = session.execute(select(TraceLink.relation, other).join(other, other.id == TraceLink.source_artefact_id)
                               .where(TraceLink.target_artefact_id == artefact.id)).all()
    to = [TraceLinkOut(relation=r, artefact_id=a.id, type=a.type, key=a.key) for r, a in outgoing]
    frm = [TraceLinkOut(relation=r, artefact_id=a.id, type=a.type, key=a.key) for r, a in incoming]
    return to, frm


def _detail(session: Session, access: ProjectAccess, artefact: Artefact, version: int | None = None) -> ArtefactDetail:
    versions = list(session.scalars(select(ArtefactVersion).where(ArtefactVersion.artefact_id == artefact.id)
                                    .order_by(ArtefactVersion.version)))
    selected = next((v for v in versions if v.version == (version or artefact.current_version)), None)
    if selected is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "version not found")
    traces_to, traced_from = _links(session, artefact)
    summary = ArtefactSummary.model_validate(artefact).model_dump()
    summary["title"] = _title(artefact.type, selected.content)
    return ArtefactDetail(
        **summary, content=selected.content, source_refs=selected.source_refs,
        versions=[VersionOut.model_validate(v) for v in versions], traces_to=traces_to, traced_from=traced_from,
        editable=_editable(session, access, artefact),
    )


@router.get("/artefacts/{artefact_id}", response_model=ArtefactDetail)
def get_artefact(artefact_id: str, access: ProjectAccess = Depends(project_access),
                 session: Session = Depends(get_session)) -> ArtefactDetail:
    return _detail(session, access, _get(session, access, artefact_id))


@router.get("/artefacts/{artefact_id}/versions/{version}", response_model=ArtefactDetail)
def get_version(artefact_id: str, version: int, access: ProjectAccess = Depends(project_access),
                session: Session = Depends(get_session)) -> ArtefactDetail:
    return _detail(session, access, _get(session, access, artefact_id), version)


@router.put("/artefacts/{artefact_id}", response_model=ArtefactDetail)
def edit_artefact(artefact_id: str, body: ArtefactEdit, access: ProjectAccess = Depends(project_access),
                  session: Session = Depends(get_session)) -> ArtefactDetail:
    artefact = _get(session, access, artefact_id)
    commands.edit_artefact(session, access.project, artefact, access.user, body.content, body.note)
    session.commit()
    session.refresh(artefact)
    return _detail(session, access, artefact)


@router.get("/source-changes/{artefact_id}/diff", response_class=PlainTextResponse)
def source_change_diff(artefact_id: str, access: ProjectAccess = Depends(project_access),
                       session: Session = Depends(get_session), services: Services = Depends(get_services)) -> str:
    artefact = _get(session, access, artefact_id)
    if artefact.type != A.SOURCE_CHANGE:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "not a source change")
    key = store.current_version(session, artefact).content["diff_storage_key"]
    return services.object_store.get(key).decode("utf-8", "replace")


@router.get("/evidence", response_class=PlainTextResponse)
def evidence(key: str, access: ProjectAccess = Depends(project_access),
             services: Services = Depends(get_services)) -> str:
    """Fetch a stored log or evidence file. Keys are confined to this project."""
    if not key.startswith(f"projects/{access.project.id}/") or key.endswith(".tar.gz"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "evidence not found")
    try:
        if not services.object_store.exists(key):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "evidence not found")
        return services.object_store.get(key).decode("utf-8", "replace")
    except InvalidObjectKey as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "evidence not found") from exc


# --------------------------------------------------------------------------- rendered views


def _with_status(session: Session, project_id: str, type_: str) -> list[dict]:
    return [{"content": store.current_version(session, a).content, "status": a.status}
            for a in store.list_artefacts(session, project_id, [type_])]


@router.get("/views/prd", response_class=PlainTextResponse)
def prd(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> str:
    pid = access.project.id
    brief = store.content_of(session, pid, A.USE_CASE_BRIEF, "BRIEF-001")
    if brief is None or not store.list_artefacts(session, pid, [A.REQUIREMENT]):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "requirements have not been generated yet")
    return render("requirements/prd.md.j2", project=access.project, brief=brief,
                  requirements=_with_status(session, pid, A.REQUIREMENT), epics=_with_status(session, pid, A.EPIC),
                  features=_with_status(session, pid, A.FEATURE), stories=_with_status(session, pid, A.USER_STORY),
                  criteria=_with_status(session, pid, A.ACCEPTANCE_CRITERION))


@router.get("/views/architecture", response_class=PlainTextResponse)
def architecture(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> str:
    pid = access.project.id
    doc = store.contents(session, pid, A.ARCHITECTURE_DOCUMENT)
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "architecture has not been generated yet")
    # Heal diagrams stored by earlier builds: Mermaid rejects many model-written diagrams unless normalised.
    doc[0] = {**doc[0], "diagram_mermaid": normalise_mermaid(doc[0]["diagram_mermaid"])}
    return render("architecture/architecture.md.j2", doc=doc[0],
                  components=store.contents(session, pid, A.COMPONENT_SPECIFICATION),
                  data_model=store.contents(session, pid, A.DATA_MODEL)[0],
                  api=store.contents(session, pid, A.API_SPECIFICATION)[0],
                  workflow=store.contents(session, pid, A.WORKFLOW_SPECIFICATION)[0],
                  decisions=store.contents(session, pid, A.ARCHITECTURE_DECISION_RECORD))


@router.get("/views/backlog", response_class=PlainTextResponse)
def backlog(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> str:
    tasks = _with_status(session, access.project.id, A.ENGINEERING_TASK)
    if not tasks:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "the delivery plan has not been generated yet")
    tasks.sort(key=lambda t: (t["content"]["milestone_order"], t["content"]["key"]))
    return render("backlog/backlog.md.j2", tasks=tasks,
                  stories_without_tasks=access.project.planning_notes.get("stories_without_tasks", []))
