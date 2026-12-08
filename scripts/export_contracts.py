"""Export JSON Schemas for every contract into contracts/artefacts, contracts/events and contracts/tools.

Usage: python scripts/export_contracts.py
"""

from __future__ import annotations

import json
from pathlib import Path

from coworker_contracts import ARTEFACT_MODELS, CAPABILITY_OUTPUT_MODELS
from coworker_contracts.events import AuditAction, AuditEventOut
from coworker_contracts.tools import SandboxResult, SandboxStep, ToolName

ROOT = Path(__file__).resolve().parents[1] / "contracts"


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    for name, model in ARTEFACT_MODELS.items():
        write(ROOT / "artefacts" / f"{name}.schema.json", model.model_json_schema())
    for name, model in CAPABILITY_OUTPUT_MODELS.items():
        write(ROOT / "artefacts" / "capabilities" / f"{name}.schema.json", model.model_json_schema())
    write(ROOT / "events" / "AuditEvent.schema.json", AuditEventOut.model_json_schema())
    write(ROOT / "events" / "audit-actions.json", {"actions": [a.value for a in AuditAction]})
    write(ROOT / "tools" / "SandboxResult.schema.json", SandboxResult.model_json_schema())
    write(ROOT / "tools" / "tool-catalogue.json", {"tools": [t.value for t in ToolName],
                                                   "sandbox_steps": [s.value for s in SandboxStep]})
    print(f"exported schemas to {ROOT}")


if __name__ == "__main__":
    main()
