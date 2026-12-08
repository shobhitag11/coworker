import type { ArtefactStatus, ProjectState } from "@/lib/types";

const STATE_TONE: Record<string, string> = {
  DRAFT: "neutral", DISCOVERY: "info", REQUIREMENTS_REVIEW: "review", REQUIREMENTS_APPROVED: "ok",
  ARCHITECTURE_REVIEW: "review", ARCHITECTURE_APPROVED: "ok", PLANNING: "review", DEVELOPMENT: "info", QA: "info",
  RELEASE_REVIEW: "review", RELEASE_READY: "ok", CLOSED: "neutral", BLOCKED: "warn", CHANGES_REQUESTED: "warn",
  CANCELLED: "neutral", FAILED: "bad",
};

export function StateBadge({ state }: { state: ProjectState | string }) {
  return <span className={`badge tone-${STATE_TONE[state] ?? "neutral"}`}>{state.replaceAll("_", " ")}</span>;
}

/** README section 4: distinguish generated, validated, approved and released artefacts. */
const STATUS_HELP: Record<ArtefactStatus, string> = {
  GENERATED: "Produced by a capability or edited; not yet validated",
  VALIDATED: "Passed deterministic validation; awaiting approval",
  APPROVED: "Approved by an authorised person",
  RELEASED: "Included in an approved release",
  SUPERSEDED: "Replaced by a later generation",
};

export function StatusBadge({ status }: { status: ArtefactStatus | string }) {
  return (
    <span className={`status status-${status.toLowerCase()}`} title={STATUS_HELP[status as ArtefactStatus] ?? status}>
      {status}
    </span>
  );
}

export function ResultBadge({ ok, label }: { ok: boolean | null | undefined; label?: string }) {
  if (ok === null || ok === undefined) return <span className="badge tone-neutral">{label ?? "not run"}</span>;
  return <span className={`badge ${ok ? "tone-ok" : "tone-bad"}`}>{label ?? (ok ? "PASS" : "FAIL")}</span>;
}

export function StatusLegend() {
  return (
    <div className="legend">
      {(Object.keys(STATUS_HELP) as ArtefactStatus[]).map((s) => (
        <span key={s}><StatusBadge status={s} /> {STATUS_HELP[s]}</span>
      ))}
    </div>
  );
}
