"""Loader for the approved technology catalogue
(``templates/architecture/technology-catalogue.yaml``)."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from .settings import REPO_ROOT

CATALOGUE_PATH = REPO_ROOT / "templates" / "architecture" / "technology-catalogue.yaml"


@dataclass(frozen=True)
class TechnologyCatalogue:
    version: str
    entries: dict[str, dict]
    scaffold_templates: dict[str, dict]

    def render_for_prompt(self) -> str:
        lines = [f"Approved technology catalogue v{self.version}:"]
        for entry_id, entry in self.entries.items():
            note = f" - {entry['notes'].strip()}" if entry.get("notes") else ""
            lines.append(f"- {entry_id} [{entry['area']}]: {entry['name']}{note}")
        lines.append("Approved scaffold templates:")
        for template_id, template in self.scaffold_templates.items():
            lines.append(f"- {template_id}: {template['description']}")
        return "\n".join(lines)


@lru_cache(maxsize=4)
def load_catalogue(path: Path = CATALOGUE_PATH) -> TechnologyCatalogue:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return TechnologyCatalogue(
        version=str(data["version"]),
        entries={e["id"]: e for e in data["entries"]},
        scaffold_templates={t["id"]: t for t in data.get("scaffold_templates", [])},
    )
