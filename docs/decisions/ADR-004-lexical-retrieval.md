# ADR-004: Lexical (BM25) retrieval for the MVP

- Status: Accepted for the MVP
- Date: 2026-11-27

## Context
README section 7 lists pgvector or an approved vector store. Embeddings require
an approved embedding endpoint, which is an open decision; pilot documents are
small.

## Decision
Chunk documents at upload and rank chunks per query with in-process BM25
(`coworker_knowledge.retrieval.search`). No document text is sent to a model
merely for indexing.

## Consequences
Good enough for short, keyword-rich business documents; weaker for semantic
matches. `search()` is the single seam to replace with pgvector once an
embedding endpoint is approved.
