"""Normalisation of model-written Mermaid diagrams.

Models often produce flowcharts that Mermaid rejects ("Syntax error in text" / "Parse error"): labels with
brackets, slashes, quotes or colons that are not quoted, nested brackets such as ``API[FastAPI ['/api']]``,
Markdown fences, literal ``\\n`` sequences or a missing diagram header. ``normalise_mermaid`` repairs these
deterministically with a bracket-aware scanner; the web app additionally parses the diagram before drawing it and
falls back to showing the source.
"""

from __future__ import annotations

import re

_FENCE = re.compile(r"^```(?:mermaid)?\s*|\s*```$", re.IGNORECASE)
_HEADER = re.compile(r"^\s*(flowchart|graph)\b", re.IGNORECASE)
_IDENT = re.compile(r"[A-Za-z_][\w-]*")
_SPECIAL = re.compile(r"""[()/:;,&<>{}#@!?.+*=%|\\'\[\]]""")
_OPEN = {"[": "]", "(": ")", "{": "}"}
_CLOSERS = set(_OPEN.values())
_KEEP = ("%%", "subgraph", "end", "classDef", "class ", "style ", "linkStyle", "direction", "click ")


def _clean_label(label: str) -> str:
    return label.replace('"', "'").replace("\\n", "<br/>").strip()


def _quote_nodes(line: str) -> str:
    """Quote every node label that needs it, matching nested brackets by depth."""
    out: list[str] = []
    i, n = 0, len(line)
    while i < n:
        char = line[i]
        start_of_word = (char.isalpha() or char == "_") and (i == 0 or not (line[i - 1].isalnum() or line[i - 1] in "_-"))
        match = _IDENT.match(line, i) if start_of_word else None
        if not (match and match.end() < n and line[match.end()] in _OPEN):
            out.append(char)
            i += 1
            continue
        ident, j, opens = match.group(0), match.end(), ""
        while j < n and line[j] in _OPEN and len(opens) < 2:
            opens += line[j]
            j += 1
        closes = "".join(_OPEN[c] for c in reversed(opens))
        depth, k, end = 0, j, -1
        while k < n:
            c = line[k]
            if c in _OPEN:
                depth += 1
            elif c in _CLOSERS:
                if depth == 0 and line.startswith(closes, k):
                    end = k
                    break
                depth = max(0, depth - 1)
            k += 1
        if end == -1:  # unbalanced: leave the remainder untouched
            out.append(line[i:])
            break
        label = line[j:end]
        stripped = label.strip()
        already_quoted = len(stripped) >= 2 and stripped.startswith('"') and stripped.endswith('"')
        if not already_quoted and (_SPECIAL.search(label) or " " in stripped):
            label = f'"{_clean_label(label)}"'
        out.append(f"{ident}{opens}{label}{closes}")
        i = end + len(closes)
    return "".join(out)


def normalise_mermaid(source: str) -> str:
    text = _FENCE.sub("", source.strip()).replace("\r\n", "\n")
    if "\n" not in text and "\\n" in text:
        text = text.replace("\\n", "\n")
    lines = [line.rstrip(";").rstrip() for line in text.split("\n") if line.strip()]
    if not lines:
        return 'flowchart LR\n  A["Application"]'
    if not _HEADER.match(lines[0]):
        lines.insert(0, "flowchart LR")
    fixed = [lines[0]]
    for line in lines[1:]:
        fixed.append(line if line.strip().startswith(_KEEP) else _quote_nodes(line))
    return "\n".join(fixed)
