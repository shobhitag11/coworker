"""Retrieval over a project's approved reference material.

The MVP uses lexical BM25 ranking computed in-process over the project's
chunks (see ADR-004). It needs no embedding model, so no document text is sent
to a model provider merely to index it. A pgvector implementation can replace
``search`` behind the same function signature once an embedding endpoint is
approved.

Retrieved passages are rendered inside ``<untrusted_document>`` delimiters by
``render_untrusted`` so prompts always mark them as data, never instructions.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from coworker_core.db import Document, DocumentChunk

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    "a an and are as at be by for from has have in is it its of on or that the this to was were will with"
    .split()
)


@dataclass(frozen=True)
class RetrievedPassage:
    document_filename: str
    chunk_ordinal: int
    text: str
    score: float
    injection_suspected: bool

    @property
    def citation(self) -> str:
        return f"{self.document_filename}#chunk-{self.chunk_ordinal}"


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 1]


def bm25_rank(query: str, documents: list[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    tokenized = [tokenize(d) for d in documents]
    if not tokenized:
        return []
    avg_len = sum(len(t) for t in tokenized) / len(tokenized) or 1.0
    doc_freq: Counter[str] = Counter()
    for tokens in tokenized:
        doc_freq.update(set(tokens))
    n = len(tokenized)
    query_terms = tokenize(query)
    scores: list[float] = []
    for tokens in tokenized:
        tf = Counter(tokens)
        score = 0.0
        for term in query_terms:
            if term not in tf:
                continue
            idf = math.log(1 + (n - doc_freq[term] + 0.5) / (doc_freq[term] + 0.5))
            freq = tf[term]
            score += idf * (freq * (k1 + 1)) / (freq + k1 * (1 - b + b * len(tokens) / avg_len))
        scores.append(score)
    return scores


def search(session: Session, project_id: str, query: str, top_k: int) -> list[RetrievedPassage]:
    rows = session.execute(
        select(DocumentChunk, Document.filename)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.project_id == project_id, Document.status == "PROCESSED")
        .order_by(Document.created_at, DocumentChunk.ordinal)
    ).all()
    if not rows:
        return []
    scores = bm25_rank(query, [chunk.text for chunk, _ in rows])
    ranked = sorted(zip(rows, scores, strict=True), key=lambda item: item[1], reverse=True)
    passages = [
        RetrievedPassage(
            document_filename=filename,
            chunk_ordinal=chunk.ordinal,
            text=chunk.text,
            score=round(score, 4),
            injection_suspected=chunk.injection_suspected,
        )
        for (chunk, filename), score in ranked[:top_k]
        if score > 0
    ]
    return passages


def render_untrusted(passages: list[RetrievedPassage]) -> str:
    if not passages:
        return "(no reference material was uploaded or none matched)"
    blocks = []
    for passage in passages:
        flag = ' injection_suspected="true"' if passage.injection_suspected else ""
        # Neutralise any delimiter look-alikes inside the passage.
        body = passage.text.replace("<", "&lt;").replace(">", "&gt;")
        blocks.append(f'<untrusted_document source="{passage.citation}"{flag}>\n{body}\n</untrusted_document>')
    return "\n\n".join(blocks)
