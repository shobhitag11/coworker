"""Scripted (recorded-response) provider - automated tests only.

It is not selectable through configuration. README section 13 recommends
"mock adapters first". This provider returns
pre-authored responses for a named scenario so that the complete workflow can
run offline, deterministically, and without sending any data to an external
model. It is used for automated tests, evaluations and the first
demonstration. It is clearly labelled in every execution record
(``provider = "scripted"``) so its output is never mistaken for live model
output.

Scenario layout::

    <scenario_dir>/
      manifest.yaml                         # name, description
      responses/<template_id>.json          # response for a template
      responses/<template_id>__<key>.json   # response for a template + scenario key
      files/...                             # raw files referenced with {"$file": "..."}

A JSON object of the form ``{"$file": "relative/path"}`` anywhere in a
response is replaced by the text of ``files/relative/path``. This keeps code
in recorded engineering responses readable and lintable.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from ..types import ModelConfigurationError, ModelRequest, ProviderResponse


class ScriptedProvider:
    name = "scripted"

    def __init__(self, scenario_dir: Path) -> None:
        self.scenario_dir = scenario_dir.resolve()
        manifest_path = self.scenario_dir / "manifest.yaml"
        if not manifest_path.is_file():
            raise ModelConfigurationError(f"scenario manifest not found: {manifest_path}")
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
        self.scenario_name: str = manifest.get("name", self.scenario_dir.name)

    def _response_path(self, request: ModelRequest) -> Path:
        responses = self.scenario_dir / "responses"
        candidates = []
        if request.scenario_key:
            candidates.append(responses / f"{request.template_id}__{request.scenario_key}.json")
        candidates.append(responses / f"{request.template_id}.json")
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        raise ModelConfigurationError(
            f"scenario '{self.scenario_name}' has no response for template '{request.template_id}'"
            + (f" and key '{request.scenario_key}'" if request.scenario_key else "")
        )

    def _resolve(self, value: Any) -> Any:
        if isinstance(value, dict):
            if set(value) == {"$file"}:
                files_root = (self.scenario_dir / "files").resolve()
                path = (files_root / value["$file"]).resolve()
                if files_root not in path.parents:
                    raise ModelConfigurationError(f"scenario file escapes files/: {value['$file']}")
                return path.read_text(encoding="utf-8")
            return {k: self._resolve(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self._resolve(v) for v in value]
        return value

    def complete(self, request: ModelRequest) -> ProviderResponse:
        path = self._response_path(request)
        payload = self._resolve(json.loads(path.read_text(encoding="utf-8")))
        text = json.dumps(payload)
        return ProviderResponse(
            text=text,
            provider=self.name,
            model=f"scripted:{self.scenario_name}",
            prompt_tokens=sum(len(m.content) for m in request.messages) // 4,
            completion_tokens=len(text) // 4,
        )
