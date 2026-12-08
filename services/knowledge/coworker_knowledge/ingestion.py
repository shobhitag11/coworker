"""Document intake: validation, text extraction and chunking.

Controls (README section 10, "Prompt-injection and malicious-document
safeguards"):

* extension allowlist, plus a content signature check for binary formats so
  a renamed executable is rejected;
* size limit (configured by ``COWORKER_UPLOAD_MAX_BYTES``);
* filename sanitisation (no paths, no control characters);
* PDF/DOCX parsing via maintained parsers - no macros or embedded objects are
  executed; only text is extracted;
* each chunk is scanned for prompt-injection patterns and flagged.
"""

from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath

from coworker_core.security import detect_prompt_injection

ALLOWED_EXTENSIONS: dict[str, str] = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".json": "application/json",
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

CHUNK_TARGET_CHARS = 1200
CHUNK_OVERLAP_CHARS = 150


class UploadRejected(ValueError):
    """The upload violates an intake rule. The message is safe to show users."""


@dataclass(frozen=True)
class ExtractedChunk:
    ordinal: int
    text: str
    injection_suspected: bool


def sanitize_filename(filename: str) -> str:
    name = PurePosixPath(filename.replace("\\", "/")).name
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r"[^A-Za-z0-9._ \-]", "_", name).strip(" .")
    if not name or name in {".", ".."}:
        raise UploadRejected("filename is empty after sanitisation")
    return name[:200]


def validate_upload(filename: str, data: bytes, max_bytes: int) -> str:
    """Validate the upload and return its content type."""
    if not data:
        raise UploadRejected("file is empty")
    if len(data) > max_bytes:
        raise UploadRejected(f"file exceeds the {max_bytes} byte limit")
    suffix = PurePosixPath(filename.lower()).suffix
    if suffix not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise UploadRejected(f"file type '{suffix or 'none'}' is not allowed (allowed: {allowed})")
    if suffix == ".pdf" and not data.startswith(b"%PDF-"):
        raise UploadRejected("file content is not a PDF")
    if suffix == ".docx":
        if not data.startswith(b"PK\x03\x04"):
            raise UploadRejected("file content is not a DOCX document")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = archive.namelist()
        except zipfile.BadZipFile as exc:
            raise UploadRejected("DOCX archive is corrupt") from exc
        if "word/document.xml" not in names:
            raise UploadRejected("DOCX archive has no document body")
        if any(n.lower().endswith("vbaproject.bin") for n in names):
            raise UploadRejected("macro-enabled documents are not allowed")
    if suffix not in {".pdf", ".docx"}:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UploadRejected("text files must be UTF-8 encoded") from exc
        if b"\x00" in data:
            raise UploadRejected("text file contains binary content")
    return ALLOWED_EXTENSIONS[suffix]


def extract_text(filename: str, data: bytes) -> str:
    suffix = PurePosixPath(filename.lower()).suffix
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages)
    if suffix == ".docx":
        import docx

        document = docx.Document(io.BytesIO(data))
        parts = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(parts)
    text = data.decode("utf-8")
    if suffix == ".json":
        return json.dumps(json.loads(text), indent=2)
    if suffix == ".csv":
        rows = list(csv.reader(io.StringIO(text)))
        return "\n".join(" | ".join(row) for row in rows)
    return text


def chunk_text(text: str) -> list[ExtractedChunk]:
    """Split text into paragraph-aligned chunks of roughly CHUNK_TARGET_CHARS."""
    normalized = re.sub(r"\r\n?", "\n", text)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", normalized) if p.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        while len(paragraph) > CHUNK_TARGET_CHARS:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(paragraph[:CHUNK_TARGET_CHARS])
            paragraph = paragraph[CHUNK_TARGET_CHARS - CHUNK_OVERLAP_CHARS :]
        if len(current) + len(paragraph) + 2 > CHUNK_TARGET_CHARS and current:
            chunks.append(current)
            current = current[-CHUNK_OVERLAP_CHARS:] + "\n\n" + paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current:
        chunks.append(current)
    return [
        ExtractedChunk(ordinal=i, text=chunk, injection_suspected=bool(detect_prompt_injection(chunk)))
        for i, chunk in enumerate(chunks)
    ]
