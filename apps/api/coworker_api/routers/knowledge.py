"""Knowledge upload and discovery clarification endpoints."""

from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from coworker_contracts.enums import ActorType, DataClassification, ProjectRole, ProjectState
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.db import ClarificationQuestion, Document, DocumentChunk, new_id
from coworker_knowledge import UploadRejected, chunk_text, extract_text, sanitize_filename, validate_upload
from coworker_orchestrator import commands
from coworker_orchestrator.context import Services

from ..deps import ProjectAccess, get_services, get_session, project_access
from ..schemas import AnswerIn, ChunkOut, DocumentOut, QuestionOut

router = APIRouter(prefix="/api/projects/{project_id}", tags=["knowledge"])

#: Uploads are accepted while the co-worker is still forming its understanding.
UPLOAD_STATES = {ProjectState.DRAFT.value, ProjectState.DISCOVERY.value}


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(access: ProjectAccess = Depends(project_access),
                   session: Session = Depends(get_session)) -> list[Document]:
    return list(session.scalars(select(Document).where(Document.project_id == access.project.id)
                                .order_by(Document.created_at)))


@router.post("/documents", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    classification: DataClassification = Form(...),
    synthetic_or_approved: bool = Form(...),
    access: ProjectAccess = Depends(project_access),
    session: Session = Depends(get_session),
    services: Services = Depends(get_services),
) -> Document:
    access.require_any(ProjectRole.PRODUCT_OWNER, ProjectRole.CONTRIBUTOR)
    project = access.project
    if project.state not in UPLOAD_STATES:
        raise HTTPException(status.HTTP_409_CONFLICT, "documents can only be added in DRAFT or DISCOVERY")
    settings = services.settings
    data = await file.read(settings.upload_max_bytes + 1)
    raw_name = file.filename or "upload"

    def reject(reason: str) -> None:
        record_audit(session, action=AuditAction.DOCUMENT_REJECTED, actor_type=ActorType.USER,
                     actor_id=access.user.id, project_id=project.id, entity_type="Document", entity_id=None,
                     details={"filename": raw_name[:200], "reason": reason})
        session.commit()
        raise HTTPException(422, reason)

    # Data-handling rules (README section 10): classification is mandatory, the
    # uploader attests the material is synthetic or approved, and classes not
    # approved for this environment are refused.
    if not synthetic_or_approved:
        reject("only synthetic or explicitly approved material may be uploaded (README 3.4)")
    if classification.value not in settings.allowed_classifications:
        reject(f"{classification.value} material is not permitted in this environment")
    try:
        filename = sanitize_filename(raw_name)
        content_type = validate_upload(filename, data, settings.upload_max_bytes)
        text = extract_text(filename, data)
    except UploadRejected as exc:
        reject(str(exc))
    except Exception:  # parser failure on malformed input
        reject("the file could not be parsed")

    chunks = chunk_text(text)
    document_id = new_id()
    storage_key = f"projects/{project.id}/documents/{document_id}/{filename}"
    services.object_store.put(storage_key, data)
    document = Document(
        id=document_id, project_id=project.id, filename=filename, content_type=content_type, size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(), storage_key=storage_key, classification=classification.value,
        synthetic_or_approved=True, status="PROCESSED", chunk_count=len(chunks),
        injection_suspected=any(c.injection_suspected for c in chunks), uploaded_by=access.user.id,
    )
    session.add(document)
    session.add_all(DocumentChunk(document_id=document_id, project_id=project.id, ordinal=c.ordinal, text=c.text,
                                  injection_suspected=c.injection_suspected) for c in chunks)
    record_audit(session, action=AuditAction.DOCUMENT_UPLOADED, actor_type=ActorType.USER, actor_id=access.user.id,
                 project_id=project.id, entity_type="Document", entity_id=document_id,
                 details={"filename": filename, "classification": classification.value, "chunks": len(chunks),
                          "injection_suspected": document.injection_suspected})
    session.commit()
    return document


@router.get("/documents/{document_id}/chunks", response_model=list[ChunkOut])
def document_chunks(document_id: str, access: ProjectAccess = Depends(project_access),
                    session: Session = Depends(get_session)) -> list[DocumentChunk]:
    return list(session.scalars(select(DocumentChunk).where(
        DocumentChunk.document_id == document_id, DocumentChunk.project_id == access.project.id
    ).order_by(DocumentChunk.ordinal)))


@router.get("/questions", response_model=list[QuestionOut])
def list_questions(access: ProjectAccess = Depends(project_access),
                   session: Session = Depends(get_session)) -> list[ClarificationQuestion]:
    return list(session.scalars(select(ClarificationQuestion).where(
        ClarificationQuestion.project_id == access.project.id).order_by(ClarificationQuestion.key)))


@router.put("/questions/{question_id}", response_model=QuestionOut)
def answer_question(question_id: str, body: AnswerIn, access: ProjectAccess = Depends(project_access),
                    session: Session = Depends(get_session)) -> ClarificationQuestion:
    access.require_any(ProjectRole.PRODUCT_OWNER, ProjectRole.CONTRIBUTOR)
    question = session.get(ClarificationQuestion, question_id)
    if question is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "question not found")
    commands.answer_question(session, access.project, question, access.user, body.answer)
    session.commit()
    return question
