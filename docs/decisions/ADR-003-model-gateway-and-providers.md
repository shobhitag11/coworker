# ADR-003: Model gateway with structured output and pluggable providers

- Status: Accepted
- Date: 2026-11-27

## Context
README section 7: do not depend on one model provider; use a gateway that
supports approved models, records versions, and applies policy, logging and
evaluation. Approved endpoints are an open decision (README 16).

## Decision
`ModelGateway` owns secret redaction, JSON parsing, Pydantic validation with a
bounded repair attempt and metering. Providers implement one method,
`complete(request)` (structured output) and, for agent loops, `chat(messages,
tools)`. Implemented providers: `openai` (default; REST chat completions with
`json_schema` output and function tools) and `azure_openai`. A missing key does
not stop the platform; calls fail with a clear configuration error. The gateway
retries transient errors (3 retries with backoff) before the job-level retry.

## Consequences
Capabilities never see unvalidated model output. Changing provider is
configuration plus an evaluation run (`make evaluate`).
