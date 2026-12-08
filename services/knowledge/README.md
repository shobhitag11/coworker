# services/knowledge - Knowledge intake and retrieval

`coworker_knowledge`: upload validation (type allowlist, signatures, size,
macro-enabled DOCX refused), text extraction (txt, md, csv, json, yaml, pdf,
docx), paragraph chunking with prompt-injection flags, BM25 retrieval and
`render_untrusted` for prompts. See ADR-004.
