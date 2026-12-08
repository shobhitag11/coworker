"""Markdown rendering of artefacts from the Jinja templates in ``templates/``.

Rendering is deterministic: documents such as the PRD, release notes, API
reference and test evidence are produced from stored data, so they always
match the underlying records.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from coworker_core.settings import REPO_ROOT


@lru_cache(maxsize=1)
def _environment() -> Environment:
    return Environment(  # nosec B701 - renders Markdown, not HTML
        loader=FileSystemLoader(str(REPO_ROOT / "templates")),
        undefined=StrictUndefined, autoescape=False, trim_blocks=True, lstrip_blocks=True,  # noqa: S701
    )


def render(template: str, **context: Any) -> str:
    return _environment().get_template(template).render(**context)


def openapi_operations(openapi: dict[str, Any]) -> list[dict[str, Any]]:
    operations = []
    for path, methods in sorted(openapi.get("paths", {}).items()):
        for method, operation in sorted(methods.items()):
            if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                continue
            operations.append({
                "method": method.upper(), "path": path,
                "summary": operation.get("summary") or operation.get("operationId", ""),
                "tags": operation.get("tags", []),
                "parameters": [p.get("name") for p in operation.get("parameters", [])],
                "has_body": "requestBody" in operation,
                "responses": sorted(operation.get("responses", {}).keys()),
            })
    return operations
