# Security, governance and responsible execution

Status of each minimum control from README section 10. "Implemented" means
present in code and covered by tests; "Deployment" means it depends on the
hosting environment, which is an open decision (README section 16).

| Control (README 10) | Status | Implementation | Tests |
|---|---|---|---|
| SSO, RBAC, project-level boundaries | RBAC and boundaries implemented; SSO pending | Development identity provider (`integrations/identity`) issues HS256 JWTs (secret from `COWORKER_JWT_SECRET`, min. 32 chars). Roles are read from `project_members` on every request. Non-members get 404 and the attempt is audited. Dev sign-in refuses production. | `tests/security/test_access_control.py` |
| Data classification and handling rules | Implemented | Uploads require a classification and an attestation that material is synthetic or approved; `COWORKER_ALLOWED_CLASSIFICATIONS` (default excludes RESTRICTED). Rejections are audited. | `test_uploads_and_injection.py` |
| Tenant and project isolation | Implemented (single tenant) | All project data queried by project id; evidence keys confined to `projects/<id>/`; per-project git repository and workspaces. Multi-tenant isolation is Phase 5. | access-control and evidence tests |
| Encryption in transit and at rest | Deployment | Run the API behind TLS and use encrypted PostgreSQL/object storage volumes provided by the approved platform. Not configured in the local environment. | - |
| Secrets never in prompts, logs or source | Implemented | `coworker_core.security`: the gateway redacts secrets from every prompt; audit details and tool logs are redacted; generated change sets containing secrets are refused; workspace secret scan is a blocking QA gate. Settings use `SecretStr`. | `test_security_utils.py`, `test_gateway.py`, `test_workflow_variants.py::test_secret_in_generated_code_is_rejected` |
| Sandboxed execution with resource/network limits | Partially implemented | Local process (ADR-014): clean environment, no secrets, package install disabled, CPU-time and file-size limits, timeout + process-group kill. No network namespace, filesystem or memory isolation. | `test_sandbox_command.py`, end-to-end test |
| Allowlisted tools and destinations | Implemented | Fixed sandbox steps (`STEP_COMMANDS`), allowlisted git operations with hooks disabled, file-change policy per stage. Capabilities have no tools. | `test_file_changes.py`, `test_git_adapter.py` |
| Human approval for requirements, architecture, merge, data release, deployment | Implemented for requirements, architecture, plan, merge and release package | `approval_matrix.py`; approvals pin exact artefact versions; stale or blocked approvals are refused. The platform never deploys to production or releases business data. | workflow tests |
| Audit events | Implemented | `audit_events` (append-only in application code) for user actions, state changes, approvals, artefact versions, jobs, agent executions, tool invocations, gates, access denials. | happy-path and security tests |
| Dependency, vulnerability, static and secret scanning | Dependency allowlist, static analysis (ruff), SAST (bandit) and secret scanning implemented; CVE scanning pending | QA gates in `stages/delivery.py`. Vulnerability (CVE) scanning of the approved dependency set requires an approved scanner with network access to advisories; it is not run because the sandbox is offline. | `test_scans.py` |
| Retention, deletion and access policies | Pending decision | README section 16 open decision; data is kept in PostgreSQL and `var/`. | - |
| Prompt-injection and malicious-document safeguards | Implemented | Type/signature/size checks, macro-enabled DOCX refused, filenames sanitised; chunks scanned and flagged; retrieved text wrapped in `<untrusted_document>` with delimiters escaped; system rules forbid following document instructions; outputs are data only and schema-validated. | `test_ingestion_and_retrieval.py`, `test_uploads_and_injection.py` |
| Model/provider approval, data boundary, version tracking | Version tracking implemented | Provider selected by configuration; every call records provider, model, template id/version/hash. Which endpoints are approved is an open decision; use only an endpoint approved for the data in the use case. | happy-path test |

## Approval matrix (as implemented)

| Activity | Co-worker | Human control |
|---|---|---|
| Discovery brief | generates questions and brief | product_owner approves (DISCOVERY_BRIEF) |
| Requirements, EPICs, stories | generates | product_owner approves baseline |
| Architecture | proposes | architect approves |
| Implementation tasks | generates | technical_lead approves the plan (may edit tasks) |
| Source code | modifies the sandbox branch only | engineer approves CODE_MERGE after reviewing diffs and evidence |
| Tests and static checks | executes allowlisted checks | failures block; reviewer may revise or retry |
| Release package | prepares | release_owner approves (RELEASE) |
| Production deployment | not performed | outside the platform |
| Release of business data | not performed | outside the platform |

The approver must hold the role on the project; administrators can view all
projects but cannot approve without the role.

## Autonomous builds and live preview

* In autonomous mode gates are decided by the platform only when the
  deterministic validator for the gate passed; the decision is recorded with
  `decided_by` empty and an explicit reason (ADR-009). Supervised mode keeps
  every gate with people.
* The engineering tool loop cannot execute anything itself: each tool call is
  performed by the orchestrator under the same file policy; checks run only in
  the network-less sandbox.
* The **preview** process must listen on a port, so it is bound to 127.0.0.1
  only (outbound network is not blocked). It is otherwise locked down: read-only root and workspace, tmpfs
  `/tmp`, `--cap-drop ALL`, `no-new-privileges`, non-root, CPU/memory/PID
  limits, published on `127.0.0.1` only. For shared environments, place
  previews on an egress-restricted network.

## Team, tickets, changes and launcher

* **Tickets are a record, not a control path.** Comments and re-assignment by people change ticket data only;
  they do not start work or alter gates. Only members with a project role can comment or edit; all ticket
  changes are written to the ticket's change log (actor, field, old and new value).
* **Specialist and agent comments are model output**: stored as text, rendered as Markdown without raw HTML.
* **Change requests are gated like the first build** (CHANGE_IMPACT, CODE_MERGE, RELEASE). The change
  analysis can never overwrite an existing requirement or task (key collisions are blocking and the colliding
  item is not stored), and the previous version stays tagged and downloadable.
* **Launcher scripts** (`run.bat`, `run.command`, `run.sh`) are fixed text generated by the platform (no model
  output is interpolated except the project name and version), start only the downloaded application on
  `localhost`, install nothing globally and make no network calls other than the package managers of the
  package managers (`pip`, `npm`). Users should review the source before running generated code on a
  machine that holds sensitive data; the application uses a demo sign-in and synthetic data.

## Threat notes

* **Compromised model output** can at most propose data or a change set. It
  cannot run anything on the host; change sets are policy-checked; code runs
  only in the sandbox; humans approve merges.
* **Local sandbox (ADR-014)** has no network namespace or filesystem isolation. Run the worker on a
  dedicated host or replace `LocalSandboxRunner` with a stronger isolation runtime
  (e.g. gVisor/Kata or ephemeral VMs) behind the same `SandboxRunner`
  protocol for shared environments.
* **Development identity** has no authentication strength and must never be
  exposed outside a developer machine.
