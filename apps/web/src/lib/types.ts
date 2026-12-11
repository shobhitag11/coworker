// Types mirroring apps/api/coworker_api/schemas.py.

export type ProjectState =
  | "DRAFT" | "DISCOVERY" | "REQUIREMENTS_REVIEW" | "REQUIREMENTS_APPROVED" | "ARCHITECTURE_REVIEW"
  | "ARCHITECTURE_APPROVED" | "PLANNING" | "DEVELOPMENT" | "QA" | "RELEASE_REVIEW" | "RELEASE_READY" | "CLOSED"
  | "BLOCKED" | "CHANGES_REQUESTED" | "CANCELLED" | "FAILED";

export type ArtefactStatus = "GENERATED" | "VALIDATED" | "APPROVED" | "RELEASED" | "SUPERSEDED";

export interface User { id: string; email: string; display_name: string; is_admin: boolean }

export interface Job {
  id: string; job_type: string; status: string; attempts: number; max_attempts: number;
  last_error: string | null; payload: Record<string, unknown>; result: Record<string, unknown>;
  created_at: string; started_at: string | null; finished_at: string | null; requested_by: string;
}

export interface ProjectSummary {
  id: string; key: string; name: string; state: ProjectState; paused: boolean; created_at: string; updated_at: string;
}

export interface Project extends ProjectSummary {
  problem_statement: string; desired_outcome: string; target_users: string; constraints: string; systems: string;
  success_measures: string; previous_state: ProjectState | null; status_reason: string | null; autonomy: string;
  pending_revision_gate: string | null; increment: number; my_roles: string[]; available_actions: string[];
  active_job: Job | null; pending_approvals: number; artefact_counts: Record<string, number>;
  accelerator: string | null;
}

export interface Member { id: string; user: User; role: string }

export interface DocumentInfo {
  id: string; filename: string; content_type: string; size_bytes: number; sha256: string; classification: string;
  synthetic_or_approved: boolean; status: string; injection_suspected: boolean; chunk_count: number;
  error: string | null; created_at: string;
}
export interface Chunk { ordinal: number; text: string; injection_suspected: boolean }

export interface Question {
  id: string; key: string; round: number; question: string; rationale: string; category: string; blocking: boolean;
  status: "OPEN" | "ANSWERED" | "WITHDRAWN"; answer: string | null; answered_at: string | null;
}

export interface ArtefactSummary {
  id: string; type: string; key: string; status: ArtefactStatus; current_version: number; owner: string;
  updated_at: string; title: string | null;
}
export interface Version {
  version: number; content_hash: string; created_by_type: string; created_by: string;
  agent_execution_id: string | null; change_note: string | null; created_at: string;
}
export interface TraceLink { relation: string; artefact_id: string; type: string; key: string }
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Json = any;
export interface ArtefactDetail extends ArtefactSummary {
  content: Json; source_refs: Json[]; versions: Version[]; traces_to: TraceLink[]; traced_from: TraceLink[];
  editable: boolean;
}

export interface Finding { code: string; severity: "blocking" | "warning"; message: string; refs: string[] }

export interface Approval {
  id: string; gate: string; status: string; required_role: string; summary: string;
  snapshot: { artefact_id: string; type: string; key: string; version: number }[];
  decided_by: string | null; decided_at: string | null; decision_reason: string | null; created_at: string;
  description: string; validation_gate: string; validation_passed: boolean | null;
  validation_findings: Finding[]; can_decide: boolean;
}

export interface AuditEvent {
  id: string; actor_type: string; actor_id: string; action: string; entity_type: string | null;
  entity_id: string | null; details: Record<string, unknown>; created_at: string;
}
export interface AgentExecution {
  id: string; job_id: string | null; capability: string; template_id: string; template_version: string;
  template_hash: string; provider: string; model: string; input_refs: Json[]; output_refs: Json[]; status: string;
  prompt_tokens: number; completion_tokens: number; latency_ms: number; error: string | null; started_at: string;
}
export interface ToolInvocation {
  id: string; job_id: string | null; tool: string; arguments: Record<string, unknown>; status: string;
  exit_code: number | null; duration_ms: number; output_storage_key: string | null; summary: string | null;
  started_at: string;
}
export interface GateResult { id: string; job_id: string | null; gate: string; passed: boolean; findings: Finding[]; created_at: string }

export interface TraceRow {
  requirement: string; story: string | null; acceptance_criterion: string | null; tasks: string[];
  source_changes: string[]; test_cases: string[]; test_outcomes: Record<string, string>;
}
export interface Traceability {
  rows: TraceRow[]; coverage: Record<string, number | null>; latest_test_execution: string | null;
}
export interface Metrics {
  traceability_coverage: Record<string, number | null>;
  story_acceptance_rate_pct: number | null; build_success_rate_pct: number | null; test_pass_rate_pct: number | null;
  human_interventions: Record<string, number>;
  cost_and_latency_by_capability: { capability: string; model_calls: number; prompt_tokens: number;
    completion_tokens: number; model_latency_ms: number }[];
  elapsed_seconds_by_stage: Record<string, number>; unresolved_security_findings: number;
}

export interface BuildEvent {
  id: number; job_id: string | null; stage: string | null; kind: string; message: string;
  data: Record<string, unknown>; created_at: string;
}
export interface PreviewState { running: boolean; url: string | null }
export interface FileListing { ref: string; files: string[] }
export interface Health { status: string; model: { provider: string; model: string | null; configured: boolean }; builder?: { ready: boolean; problem: string | null } }

// ---- team, tickets, changes ------------------------------------------------
export interface AgentBrief { id: string; key: string; name: string; role: string; capability: string; email: string }
export interface NowItem { agent: AgentBrief | null; ticket_key: string; ticket_title: string; ticket_status: string; phase: string }
export interface Now { working: NowItem[]; active_agent_keys: string[]; last_event: string | null; last_event_at: string | null }
export interface Agent extends AgentBrief {
  persona: string; responsibilities: string[]; skills: string[]; workload: Record<string, number>;
}
export type TicketStatus = "BACKLOG" | "TODO" | "IN_PROGRESS" | "IN_REVIEW" | "BLOCKED" | "DONE" | "CANCELLED";
export interface TicketSummary {
  id: string; key: string; type: "epic" | "story" | "task" | "bug" | "change"; title: string; status: TicketStatus;
  priority: string; phase: string; increment: number; assignee: AgentBrief | null; reporter: string;
  parent_key: string | null; labels: string[]; depends_on: string[]; task_key: string | null; comment_count: number;
  commit_count: number; created_at: string; updated_at: string; done_at: string | null;
}
export interface TicketComment {
  id: string; author_type: "agent" | "user" | "system"; author_name: string; author_ref: string | null; kind: string;
  body: string; meta: Record<string, unknown>; created_at: string;
}
export interface TicketEventRow {
  id: string; actor_type: string; actor_name: string; field: string; old_value: string | null; new_value: string | null;
  created_at: string;
}
export interface TicketDetail extends TicketSummary {
  description: string; approach: string; definition_of_done: string[]; commits: { key: string; sha: string; summary: string }[];
  artefact_refs: { type: string; key: string }[]; started_at: string | null; comments: TicketComment[];
  events: TicketEventRow[]; children: TicketSummary[]; blocked_by: TicketSummary[];
}
export interface DownloadStatus { ready: boolean; version: string; reasons: string[]; released_versions: string[] }
export interface ReleaseChanges {
  version: string; compared_with: string | null; truncated: boolean; patch: string;
  files: { path: string; status: string; additions: number; deletions: number }[];
}
export interface Release {
  version: string; tag: string; key: string; commit_sha: string; created_at: string; release_notes_md: string;
  known_limitations: string[]; test_execution_ref: string; change_ticket: string | null; current: boolean;
}

export interface Lesson {
  id: string; capability: string; source_project: string; symptom: string; fix: string; failed_attempts: string[];
  times_used: number; times_helped: number; pinned: boolean; disabled: boolean; created_at: string;
}
export interface MemorySummary {
  total: number; pinned: number; helped: number; by_capability: Record<string, number>;
  builds: { project: string; rework_rounds: number }[];
}

export interface ChatEntry {
  id: string; role: "user" | "assistant" | "step"; author: string; content: string; created_at: string;
  ticket: { key: string; title: string; status: string } | null;
}
export interface Chat { entries: ChatEntry[]; busy: boolean }
