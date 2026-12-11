"""Build-from-use-case endpoints: start a build, follow it live, browse the
generated code, run a preview, and download the application."""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from coworker_core.db import ProjectEvent, User
from coworker_execution.launcher import add_launcher_to_zip
from coworker_execution.preview import PreviewError
from coworker_execution.sandbox import SandboxUnavailable
from coworker_git import GitError, origin_archive, origin_diff, origin_list_files, origin_read_file, origin_ref, origin_tags
from coworker_model_gateway import provider_status
from coworker_orchestrator import commands
from coworker_orchestrator.accelerator import find_sample
from coworker_orchestrator.context import Services
from coworker_orchestrator.reporting import download_readiness
from coworker_orchestrator.stages.delivery import prepare_preview_workspace

from ..deps import ProjectAccess, commit_and_dispatch, current_user, get_services, get_session, project_access
from ..schemas import BuildCreate, EventOut, PreviewOut, ProjectDetail
from .projects import _detail

router = APIRouter(tags=["builds"])


@router.post("/api/builds", response_model=ProjectDetail, status_code=status.HTTP_201_CREATED)
def start_build(body: BuildCreate, session: Session = Depends(get_session), user: User = Depends(current_user),
                services: Services = Depends(get_services)) -> ProjectDetail:
    """Create a project from a use-case description and start building it."""
    check = getattr(services.sandbox, "ensure_available", None)
    if check is not None:
        try:
            check()
        except SandboxUnavailable as exc:  # fail now, not after five stages
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"Cannot build yet: {exc}") from exc
    if not provider_status(services.settings)["configured"] and find_sample(services.settings, body.use_case) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "No AI key is set, so only the three sample use cases can be built. Click one of the "
                            "examples without editing it, or add COWORKER_OPENAI_API_KEY to .env and restart.")
    project, _job = commands.create_build(session, services.settings, user, use_case=body.use_case,
                                          name=body.name, autonomy=body.autonomy)
    commit_and_dispatch(session, services, project.id)
    session.refresh(project)
    return _detail(session, ProjectAccess(project, user, commands.user_roles(session, project, user)))


@router.get("/api/projects/{project_id}/events", response_model=list[EventOut])
def events(after: int = Query(default=0, ge=0), limit: int = Query(default=500, ge=1, le=2000),
           access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)):
    """Live progress feed; poll with ``after`` = the last id received."""
    return list(session.scalars(select(ProjectEvent).where(ProjectEvent.project_id == access.project.id,
                                                           ProjectEvent.id > after)
                                .order_by(ProjectEvent.id).limit(limit)))


def _origin(services: Services, access: ProjectAccess) -> Path:
    return services.settings.repositories_dir / f"{access.project.key.lower()}.git"


def _ref(services: Services, access: ProjectAccess, requested: str | None) -> str:
    branch = f"coworker/increment-{access.project.increment}"
    ref = origin_ref(_origin(services, access), *([requested] if requested else [branch, "main"]))
    if ref is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no code has been generated yet")
    return ref


@router.get("/api/projects/{project_id}/files")
def files(ref: str | None = None, access: ProjectAccess = Depends(project_access),
          services: Services = Depends(get_services)) -> dict:
    resolved = _ref(services, access, ref)
    try:
        return {"ref": resolved, "files": origin_list_files(_origin(services, access), resolved)}
    except GitError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.get("/api/projects/{project_id}/files/content")
def file_content(path: str, ref: str | None = None, access: ProjectAccess = Depends(project_access),
                 services: Services = Depends(get_services)) -> dict:
    resolved = _ref(services, access, ref)
    try:
        return {"ref": resolved, "path": path, "content": origin_read_file(_origin(services, access), resolved, path)}
    except GitError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "file not found") from exc


@router.get("/api/projects/{project_id}/download-status")
def download_status(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session),
                    services: Services = Depends(get_services)) -> dict:
    """Whether the latest code may be downloaded, with the reasons when it may not."""
    return download_readiness(session, access.project, origin_tags(_origin(services, access)))


@router.get("/api/projects/{project_id}/releases/{version}/changes")
def release_changes(version: str, access: ProjectAccess = Depends(project_access),
                    services: Services = Depends(get_services)) -> dict:
    """What changed in a released version compared with the one before it (the AI's fix or improvement)."""
    origin = _origin(services, access)
    tags = origin_tags(origin)
    tag = f"v{version.lstrip('v')}"
    if tag not in tags:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{tag} was not found")
    older = [t for t in tags if t != tag and _version_key(t) < _version_key(tag)]
    if not older:
        return {"version": tag[1:], "compared_with": None, "files": [], "patch": "", "truncated": False}
    base = older[0]
    try:
        return {"version": tag[1:], "compared_with": base[1:], **origin_diff(origin, base, tag)}
    except GitError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


def _version_key(tag: str) -> tuple[int, ...]:
    return tuple(int(p) for p in tag.lstrip("v").split(".") if p.isdigit())


@router.get("/api/projects/{project_id}/download")
def download(background: BackgroundTasks, ref: str | None = None, version: str | None = None, launcher: bool = True,
             access: ProjectAccess = Depends(project_access), services: Services = Depends(get_services),
             session: Session = Depends(get_session)) -> FileResponse:
    """Download the generated application as a zip.

    By default the zip also contains one-click launchers (``run.bat``, ``run.command``, ``run.sh``) and
    ``START-HERE.md`` so it can be started on any computer without further steps. ``version`` (e.g. ``0.1.0``)
    selects a tagged release; otherwise the latest release (``main``), else the work-in-progress branch."""
    origin = _origin(services, access)
    wanted = f"v{version.lstrip('v')}" if version else ref
    if not (version and wanted in origin_tags(origin)):  # a tagged release was verified when it was released
        readiness = download_readiness(session, access.project, origin_tags(origin))
        if not readiness["ready"]:
            raise HTTPException(status.HTTP_409_CONFLICT, "The code can be downloaded only when the build went smoothly. "
                                + " ".join(readiness["reasons"]))
    resolved = origin_ref(origin, *([wanted] if wanted else ["main", f"coworker/increment-{access.project.increment}"]))
    if resolved is None or not origin_list_files(origin, resolved):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no code has been generated yet" if not wanted
                            else f"{wanted} was not found")
    handle = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)  # noqa: SIM115 - removed after response
    handle.close()
    output = Path(handle.name)
    prefix = f"{access.project.key.lower()}/"
    origin_archive(origin, resolved, output, fmt="zip", prefix=prefix)
    label = (resolved[1:] if resolved.startswith("v") else f"0.{access.project.increment}.0-wip")
    if launcher:
        output.write_bytes(add_launcher_to_zip(output.read_bytes(), prefix=prefix, name=access.project.name,
                                               key=access.project.key, version=label))
    background.add_task(output.unlink, missing_ok=True)
    return FileResponse(output, media_type="application/zip",
                        filename=f"{access.project.key.lower()}-{label}.zip")


@router.get("/api/projects/{project_id}/preview", response_model=PreviewOut)
def preview_status(access: ProjectAccess = Depends(project_access),
                   services: Services = Depends(get_services)) -> PreviewOut:
    info = services.preview.status(access.project.key) if services.preview else None
    return PreviewOut(running=info is not None, url=info.url if info else None)


@router.post("/api/projects/{project_id}/preview", response_model=PreviewOut)
def start_preview(access: ProjectAccess = Depends(project_access), services: Services = Depends(get_services)):
    """(Re)start the preview from the released ``main`` branch."""
    if services.preview is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "preview is not available")
    if origin_ref(_origin(services, access), "main") is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "the application has not been released to main yet")
    try:
        workspace = prepare_preview_workspace(services, access.project, services.sandbox.run)
        info = services.preview.start(access.project.key, workspace)
    except (PreviewError, GitError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return PreviewOut(running=True, url=info.url)


@router.delete("/api/projects/{project_id}/preview", response_model=PreviewOut)
def stop_preview(access: ProjectAccess = Depends(project_access), services: Services = Depends(get_services)):
    if services.preview:
        services.preview.stop(access.project.key)
    return PreviewOut(running=False)
