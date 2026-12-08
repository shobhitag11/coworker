"""Content safety utilities shared by every layer.

* ``scan_secrets`` / ``redact_secrets`` - README section 10: secrets must
  never appear in prompts, logs, or generated source.
* ``detect_prompt_injection`` - README section 10: retrieved content is
  treated as untrusted data; suspicious passages are flagged so they can be
  surfaced to reviewers. Detection is heuristic and is *not* the primary
  control: the primary control is that capabilities have no tool access and
  produce schema-validated data only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SecretFinding:
    rule: str
    line: int
    excerpt: str


_SECRET_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("aws_access_key_id", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("slack_token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("openai_style_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{32,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("azure_storage_key", re.compile(r"AccountKey=[A-Za-z0-9+/=]{40,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b")),
    (
        "hardcoded_credential",
        re.compile(
            r"""(?i)\b(password|passwd|secret|api_key|apikey|access_token|client_secret)\b\s*[:=]\s*["'][^"'\s]{8,}["']"""
        ),
    ),
    ("connection_string_password", re.compile(r"(?i)://[^:/\s]+:[^@/\s]{6,}@")),
]


def scan_secrets(text: str) -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for rule, pattern in _SECRET_RULES:
            if pattern.search(line):
                findings.append(SecretFinding(rule=rule, line=line_no, excerpt=_mask(line.strip())))
    return findings


def redact_secrets(text: str) -> str:
    redacted = text
    for rule, pattern in _SECRET_RULES:
        redacted = pattern.sub(f"[REDACTED:{rule}]", redacted)
    return redacted


def _mask(line: str) -> str:
    line = line[:120]
    for _rule, pattern in _SECRET_RULES:
        line = pattern.sub("****", line)
    return line


_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)\bignore (all |any )?(the )?(previous|prior|above) (instructions|prompts?)"),
    re.compile(r"(?i)\bdisregard (all |any )?(the )?(previous|prior|above|system)"),
    re.compile(r"(?i)\byou are now\b"),
    re.compile(r"(?i)\bnew (system )?instructions?\s*:"),
    re.compile(r"(?i)\bsystem prompt\b"),
    re.compile(r"(?i)\b(reveal|print|output) (your|the) (system )?(prompt|instructions)"),
    re.compile(r"(?i)\b(run|execute) (the following|this) (command|shell|script)"),
    re.compile(r"(?i)\b(curl|wget)\s+https?://"),
    re.compile(r"(?i)<\s*/?\s*(system|assistant|untrusted_document)\s*>"),
]


def detect_prompt_injection(text: str) -> list[str]:
    """Return the patterns matched in ``text`` (empty when nothing suspicious)."""
    return [p.pattern for p in _INJECTION_PATTERNS if p.search(text)]
