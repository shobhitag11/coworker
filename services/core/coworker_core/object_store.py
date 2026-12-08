"""Artefact and file store.

README section 7 lists "approved object storage" as the candidate; the
approved service is an open decision. ``ObjectStore`` is the interface and
``LocalObjectStore`` is the development implementation backed by the local
filesystem. Keys are validated so callers can never escape the store root.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Protocol

_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-/]{0,480}$")


class ObjectStore(Protocol):
    def put(self, key: str, data: bytes) -> str: ...
    def get(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...


class InvalidObjectKey(ValueError):
    pass


class LocalObjectStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if not _KEY_RE.match(key) or ".." in key.split("/"):
            raise InvalidObjectKey(f"invalid object key: {key!r}")
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise InvalidObjectKey(f"object key escapes store root: {key!r}")
        return path

    def put(self, key: str, data: bytes) -> str:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
        return hashlib.sha256(data).hexdigest()

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()
