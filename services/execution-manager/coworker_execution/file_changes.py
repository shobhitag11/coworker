"""Safe application of model-proposed file changes to a workspace.

Model output is untrusted. Before any byte is written the change set is
checked against these rules:

* paths are relative, normalised, and inside the workspace;
* paths fall under the prefixes the calling stage permits (for example the
  QA stage may only write ``tests/``; a defect fix may only write ``app/``);
* repository metadata, CI definitions and hidden files are never writable;
* only text files with allowlisted extensions, bounded in size;
* no secrets (README section 10).

Violations raise ``UnsafeChangeError``; nothing is written in that case.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from coworker_contracts.capabilities import FileChange
from coworker_core.security import scan_secrets

MAX_FILE_BYTES = 200_000
MAX_FILES_PER_CHANGESET = 60
ALLOWED_SUFFIXES = frozenset({".py", ".html", ".css", ".js", ".jsx", ".ts", ".tsx", ".md", ".txt", ".toml", ".ini",
                              ".cfg", ".json", ".yaml", ".yml", ".sql", ".csv"})
FORBIDDEN_SEGMENTS = frozenset({"node_modules", "dist", "__pycache__"})
ALLOWED_BARE_NAMES = frozenset({".gitignore"})
_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*$")
FORBIDDEN_PREFIXES = (".git/", ".github/", ".coworker/", ".gitlab/", ".azure-pipelines/")


class UnsafeChangeError(ValueError):
    pass


@dataclass(frozen=True)
class AppliedChange:
    path: str
    action: str


def _check_path(raw: str, allowed_prefixes: tuple[str, ...]) -> str:
    if raw.startswith("/") or "\\" in raw:
        raise UnsafeChangeError(f"path must be relative POSIX: {raw!r}")
    path = PurePosixPath(raw)
    parts = path.parts
    if not parts or any(part in {"..", "."} for part in parts):
        raise UnsafeChangeError(f"path traversal is not allowed: {raw!r}")
    for part in parts:
        if part in ALLOWED_BARE_NAMES:
            continue
        if not _SEGMENT_RE.match(part):
            raise UnsafeChangeError(f"illegal path segment {part!r} in {raw!r}")
    normalised = path.as_posix()
    if FORBIDDEN_SEGMENTS.intersection(parts):
        raise UnsafeChangeError(f"path is inside a generated/dependency directory: {raw!r}")
    if normalised.startswith(FORBIDDEN_PREFIXES):
        raise UnsafeChangeError(f"path is in a protected location: {raw!r}")
    if path.name not in ALLOWED_BARE_NAMES and path.suffix not in ALLOWED_SUFFIXES:
        raise UnsafeChangeError(f"file type not allowed: {raw!r}")
    if not any(normalised == p.rstrip("/") or normalised.startswith(p) for p in allowed_prefixes):
        raise UnsafeChangeError(f"path {raw!r} is outside the permitted locations {list(allowed_prefixes)}")
    return normalised


def validate_changes(changes: list[FileChange], allowed_prefixes: tuple[str, ...]) -> list[str]:
    """Validate a change set. Returns warnings; raises UnsafeChangeError on violations."""
    if len(changes) > MAX_FILES_PER_CHANGESET:
        raise UnsafeChangeError(f"change set touches more than {MAX_FILES_PER_CHANGESET} files")
    seen: set[str] = set()
    for change in changes:
        path = _check_path(change.path, allowed_prefixes)
        if path in seen:
            raise UnsafeChangeError(f"duplicate change for {path}")
        seen.add(path)
        if change.action in {"create", "update"}:
            if change.content is None:
                raise UnsafeChangeError(f"{change.action} of {path} has no content")
            if len(change.content.encode("utf-8")) > MAX_FILE_BYTES:
                raise UnsafeChangeError(f"{path} exceeds {MAX_FILE_BYTES} bytes")
            if "\x00" in change.content:
                raise UnsafeChangeError(f"{path} contains binary content")
            secrets = scan_secrets(change.content)
            if secrets:
                rules = sorted({s.rule for s in secrets})
                raise UnsafeChangeError(f"{path} appears to contain secrets ({', '.join(rules)})")
    return []


def apply_changes(workspace: Path, changes: list[FileChange],
                  allowed_prefixes: tuple[str, ...]) -> list[AppliedChange]:
    validate_changes(changes, allowed_prefixes)
    root = workspace.resolve()
    applied: list[AppliedChange] = []
    for change in changes:
        target = (root / change.path).resolve()
        if root not in target.parents:
            raise UnsafeChangeError(f"path escapes workspace: {change.path!r}")
        if target.is_symlink():
            raise UnsafeChangeError(f"refusing to write through a symlink: {change.path!r}")
        if change.action == "delete":
            if target.is_file():
                target.unlink()
                applied.append(AppliedChange(change.path, "delete"))
            continue
        if change.action == "create" and target.exists():
            # Treat as update - models sometimes mislabel; the diff is reviewed anyway.
            pass
        target.parent.mkdir(parents=True, exist_ok=True)
        assert change.content is not None
        target.write_text(change.content if change.content.endswith("\n") else change.content + "\n",
                          encoding="utf-8")
        applied.append(AppliedChange(change.path, change.action))
    return applied
