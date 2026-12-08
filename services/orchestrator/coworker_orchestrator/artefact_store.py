"""Versioned artefact persistence and traceability links.

* Every write creates a new immutable ``ArtefactVersion``; identical content
  does not create a new version (idempotent regeneration).
* Artefacts that disappear from a regenerated package are marked
  ``SUPERSEDED`` rather than deleted, so history is preserved.
* Trace links are derived deterministically from ``*_ref`` / ``*_refs`` /
  ``depends_on`` fields - never inferred by a model.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from coworker_contracts.artefacts import ARTEFACT_MODELS
from coworker_contracts.enums import ActorType, ArtefactStatus
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.db import Artefact, ArtefactVersion, TraceLink

KEY_PREFIX_TO_TYPE: dict[str, str] = {
    "BRIEF": "UseCaseBrief",
    "REQ": "Requirement",
    "NFR": "Requirement",
    "EPIC": "Epic",
    "FEAT": "Feature",
    "US": "UserStory",
    "AC": "AcceptanceCriterion",
    "ARCH": "ArchitectureDocument",
    "ADR": "ArchitectureDecisionRecord",
    "COMP": "ComponentSpecification",
    "DM": "DataModel",
    "API": "ApiSpecification",
    "WF": "WorkflowSpecification",
    "TASK": "EngineeringTask",
    "SC": "SourceChange",
    "TP": "TestPlan",
    "TC": "TestCase",
    "TE": "TestExecution",
    "DEF": "Defect",
    "REL": "ReleasePackage",
    "RB": "Runbook",
}


def content_hash(content: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def type_for_key(key: str) -> str | None:
    return KEY_PREFIX_TO_TYPE.get(key.split("-", 1)[0])


def get_artefact(session: Session, project_id: str, type_: str, key: str) -> Artefact | None:
    return session.scalar(
        select(Artefact).where(Artefact.project_id == project_id, Artefact.type == type_, Artefact.key == key)
    )


def current_version(session: Session, artefact: Artefact) -> ArtefactVersion:
    version = session.scalar(
        select(ArtefactVersion).where(
            ArtefactVersion.artefact_id == artefact.id, ArtefactVersion.version == artefact.current_version
        )
    )
    assert version is not None, f"artefact {artefact.id} has no current version"
    return version


def upsert_artefact(
    session: Session,
    *,
    project_id: str,
    type_: str,
    content: dict[str, Any],
    created_by_type: ActorType,
    created_by: str,
    owner: str,
    agent_execution_id: str | None = None,
    change_note: str | None = None,
) -> tuple[Artefact, bool]:
    """Create the artefact or add a version. Returns (artefact, changed)."""
    model = ARTEFACT_MODELS[type_]
    validated = model.model_validate(content).model_dump(mode="json")
    key = validated["key"]
    digest = content_hash(validated)
    source_refs = validated.get("source_refs", [])
    artefact = get_artefact(session, project_id, type_, key)
    if artefact is None:
        artefact = Artefact(project_id=project_id, type=type_, key=key, status=ArtefactStatus.GENERATED,
                            current_version=1, owner=owner)
        session.add(artefact)
        session.flush()
        version_no = 1
    else:
        latest = current_version(session, artefact)
        if latest.content_hash == digest:
            if artefact.status == ArtefactStatus.SUPERSEDED:
                set_status(session, artefact, ArtefactStatus.GENERATED, actor_type=created_by_type,
                           actor_id=created_by)
                return artefact, True
            return artefact, False
        version_no = artefact.current_version + 1
        artefact.current_version = version_no
        artefact.status = ArtefactStatus.GENERATED
        artefact.owner = owner
    session.add(ArtefactVersion(
        artefact_id=artefact.id, version=version_no, content=validated, content_hash=digest,
        source_refs=source_refs, created_by_type=str(created_by_type), created_by=created_by,
        agent_execution_id=agent_execution_id, change_note=change_note,
    ))
    record_audit(
        session, action=AuditAction.ARTEFACT_VERSION_CREATED, actor_type=created_by_type, actor_id=created_by,
        project_id=project_id, entity_type=type_, entity_id=artefact.id,
        details={"key": key, "version": version_no, "change_note": change_note},
    )
    session.flush()
    return artefact, True


def supersede_missing(session: Session, project_id: str, type_: str, keep_keys: Iterable[str],
                      actor_id: str) -> list[str]:
    keep = set(keep_keys)
    superseded = []
    for artefact in list_artefacts(session, project_id, [type_]):
        if artefact.key not in keep:
            set_status(session, artefact, ArtefactStatus.SUPERSEDED, actor_type=ActorType.SYSTEM, actor_id=actor_id)
            superseded.append(artefact.key)
    return superseded


def list_artefacts(session: Session, project_id: str, types: Iterable[str],
                   include_superseded: bool = False) -> list[Artefact]:
    query = select(Artefact).where(Artefact.project_id == project_id, Artefact.type.in_(list(types)))
    if not include_superseded:
        query = query.where(Artefact.status != ArtefactStatus.SUPERSEDED)
    return list(session.scalars(query.order_by(Artefact.type, Artefact.key)))


def contents(session: Session, project_id: str, type_: str) -> list[dict[str, Any]]:
    return [current_version(session, a).content for a in list_artefacts(session, project_id, [type_])]


def content_of(session: Session, project_id: str, type_: str, key: str) -> dict[str, Any] | None:
    artefact = get_artefact(session, project_id, type_, key)
    if artefact is None or artefact.status == ArtefactStatus.SUPERSEDED:
        return None
    return current_version(session, artefact).content


def set_status(session: Session, artefact: Artefact, status: ArtefactStatus, *, actor_type: ActorType,
               actor_id: str) -> None:
    if artefact.status == status:
        return
    previous = artefact.status
    artefact.status = status
    record_audit(
        session, action=AuditAction.ARTEFACT_STATUS_CHANGED, actor_type=actor_type, actor_id=actor_id,
        project_id=artefact.project_id, entity_type=artefact.type, entity_id=artefact.id,
        details={"key": artefact.key, "from": previous, "to": status.value, "version": artefact.current_version},
    )
    # Sessions run with autoflush disabled; flush so later queries (snapshots,
    # listings) see the new status.
    session.flush()


def snapshot(session: Session, project_id: str, types: Iterable[str]) -> list[dict[str, Any]]:
    return [
        {"artefact_id": a.id, "type": a.type, "key": a.key, "version": a.current_version}
        for a in list_artefacts(session, project_id, types)
    ]


def next_key(session: Session, project_id: str, type_: str, prefix: str) -> str:
    keys = [a.key for a in list_artefacts(session, project_id, [type_], include_superseded=True)]
    numbers = [int(k.split("-")[1]) for k in keys if k.startswith(prefix + "-") and k.split("-")[1].isdigit()]
    return f"{prefix}-{(max(numbers) + 1) if numbers else 1:03d}"


def _refs_in(content: dict[str, Any]) -> list[tuple[str, str]]:
    """Yield (relation, key) pairs for every reference field in the content."""
    pairs: list[tuple[str, str]] = []
    for field, value in content.items():
        if field == "source_refs" and isinstance(value, list):
            for ref in value:
                if isinstance(ref, dict) and ref.get("kind") in {"brief", "artefact"}:
                    target = ref.get("ref", "")
                    pairs.append(("derived_from", "BRIEF-001" if ref["kind"] == "brief" else target))
            continue
        if field.endswith("_refs") or field == "depends_on":
            if isinstance(value, list):
                pairs.extend((field, v) for v in value if isinstance(v, str))
        elif field.endswith("_ref") and isinstance(value, str):
            pairs.append((field, value))
    return pairs


def rebuild_trace_links(session: Session, project_id: str) -> int:
    """Recompute all trace links for the project from current artefact content."""
    session.execute(delete(TraceLink).where(TraceLink.project_id == project_id))
    artefacts = list_artefacts(session, project_id, ARTEFACT_MODELS.keys())
    by_key = {(a.type, a.key): a for a in artefacts}
    brief = next((a for a in artefacts if a.type == "UseCaseBrief"), None)
    created: set[tuple[str, str, str]] = set()
    for artefact in artefacts:
        content = current_version(session, artefact).content
        for relation, key in _refs_in(content):
            if key.startswith("OBJ-") and brief is not None:
                target = brief
            else:
                target_type = type_for_key(key)
                target = by_key.get((target_type, key)) if target_type else None
            if target is None or target.id == artefact.id:
                continue
            marker = (artefact.id, target.id, relation)
            if marker in created:
                continue
            created.add(marker)
            session.add(TraceLink(project_id=project_id, source_artefact_id=artefact.id,
                                  target_artefact_id=target.id, relation=relation))
    session.flush()
    return len(created)
