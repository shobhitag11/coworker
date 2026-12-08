"""Demo accelerator: recognise the sample use cases whose builds are recorded in ``demo-library/``.

A sample is recognised when the use case text is (almost) the same as the one the recording was made for.
Any other use case is built from scratch by the live model.
"""

from __future__ import annotations

import re
from pathlib import Path

from coworker_core.db.models import Project
from coworker_core.settings import Settings

MATCH_THRESHOLD = 0.85


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _similarity(a: str, b: str) -> float:
    """Share of words the two texts have in common (0 to 1)."""
    first, second = _words(a), _words(b)
    return len(first & second) / len(first | second) if first | second else 0.0


def find_sample(settings: Settings, use_case: str) -> str | None:
    """The slug of the recorded sample this use case matches, if any."""
    best_slug, best_score = None, MATCH_THRESHOLD
    for text_file in sorted(Path(settings.demo_library_dir).glob("*/use_case.txt")):
        if not (text_file.parent / "scenario").is_dir():
            continue
        score = _similarity(use_case, text_file.read_text(encoding="utf-8"))
        if score >= best_score:
            best_slug, best_score = text_file.parent.name, score
    return best_slug


def sample_of(project: Project) -> str | None:
    """The recorded sample answering for this project, only while it is on its first build."""
    slug = (project.planning_notes or {}).get("accelerator")
    return slug if slug and project.increment == 1 else None
