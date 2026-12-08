"use client";

import Link from "next/link";
import { useState } from "react";

import { api } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { Approval, Question } from "@/lib/types";

import { ResultBadge } from "./Badges";
import { ErrorBox, Findings } from "./Common";
import { useProject } from "./ProjectContext";

const WHERE_TO_REVIEW: Record<string, [string, string]> = {
  DISCOVERY_BRIEF: ["discovery", "use-case brief"],
  REQUIREMENTS_BASELINE: ["requirements", "requirements and user stories"],
  ARCHITECTURE: ["architecture", "architecture"],
  DELIVERY_PLAN: ["plan", "delivery plan"],
  CODE_MERGE: ["code", "generated code (and test evidence on Quality)"],
  RELEASE: ["quality", "release package"],
};

/** Shows the gate waiting for a human decision and lets the user decide inline. */
export function ApprovalPanel() {
  const { project, version, refresh } = useProject();
  const id = project?.id;
  const pendingCount = project?.pending_approvals ?? 0;
  const approvals = useData(
    () => (id && pendingCount ? api.get<Approval[]>(`/api/projects/${id}/approvals`) : Promise.resolve([])),
    [id, version, pendingCount],
  );
  const waitingForAnswers = project?.state === "DISCOVERY" && !project?.active_job && !pendingCount;
  const questions = useData(
    () => (id && waitingForAnswers ? api.get<Question[]>(`/api/projects/${id}/questions`) : Promise.resolve([])),
    [id, version, waitingForAnswers],
  );
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pending = approvals.data?.find((a) => a.status === "PENDING");
  const open = questions.data?.filter((q) => q.status === "OPEN") ?? [];
  if (project && !pending && waitingForAnswers && open.length) {
    const answered = (questions.data?.length ?? 0) - open.length;
    return (
      <section className="card approval-panel">
        <h2>The co-worker has {open.length} question{open.length === 1 ? "" : "s"} for you</h2>
        <p>
          It needs these answers before it can finalise its understanding of the use case
          ({open.filter((q) => q.blocking).length} must be answered).{" "}
          <Link href={`/projects/${project.id}/discovery`}>Answer the questions</Link>, then choose
          <strong> Submit answers</strong> at the top of the page.
        </p>
        <ul>{open.slice(0, 5).map((q) => <li key={q.id}>{q.question}</li>)}</ul>
        {answered > 0 && <p className="muted">{answered} answered so far.</p>}
      </section>
    );
  }
  if (!project || !pending) return null;
  const [tab, label] = WHERE_TO_REVIEW[pending.gate] ?? ["approvals", "artefacts"];

  async function decide(decision: string) {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/api/projects/${project!.id}/approvals/${pending!.id}/decision`, { decision, reason: reason || null });
      setReason("");
      await refresh();
      await approvals.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function recheck() {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/api/projects/${project!.id}/approvals/${pending!.id}/recheck`);
      await approvals.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function grantRole() {
    setBusy(true);
    setError(null);
    try {
      const me = await api.get<{ email: string }>("/api/auth/me");
      await api.post(`/api/projects/${project!.id}/members`, { email: me.email, role: pending!.required_role });
      await refresh();
      await approvals.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card approval-panel">
      <div className="row">
        <h2>Your approval is needed: {pending.gate.replaceAll("_", " ").toLowerCase()}</h2>
        <span>Validation <ResultBadge ok={pending.validation_passed} /></span>
      </div>
      <p>{pending.description} <strong>{pending.summary}</strong></p>
      <p>
        Review the <Link href={`/projects/${project.id}/${tab}`}>{label}</Link>
        {" "}({pending.snapshot.length} item{pending.snapshot.length === 1 ? "" : "s"}), then decide below.
      </p>
      {pending.validation_passed === false && <Findings findings={pending.validation_findings} />}
      {pending.validation_passed === false && ["DISCOVERY_BRIEF", "REQUIREMENTS_BASELINE", "ARCHITECTURE", "DELIVERY_PLAN", "RELEASE"].includes(pending.gate) && (
        <p><button className="secondary" disabled={busy} onClick={recheck}>Re-run checks</button>{" "}
          <span className="muted small">Use after the rules changed or after you edited an item; nothing is regenerated.</span></p>
      )}
      <ErrorBox error={error} />
      {pending.can_decide ? (
        <>
          <label>Comment (required to request changes or reject)
            <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
          <div className="actions-row">
            <button disabled={busy || pending.validation_passed === false} onClick={() => decide("APPROVED")}>Approve and continue</button>
            <button className="secondary" disabled={busy || !reason.trim()} onClick={() => decide("CHANGES_REQUESTED")}>Request changes</button>
            <button className="danger" disabled={busy || !reason.trim()} onClick={() => decide("REJECTED")}>Reject</button>
          </div>
          {pending.validation_passed === false && <p className="muted">Approval is disabled until the blocking findings are fixed: request changes with guidance.</p>}
        </>
      ) : (
        <div className="notice info">
          <p>
            This step must be decided by someone with the <strong>{pending.required_role.replaceAll("_", " ")}</strong> role on
            this project, and you do not have it. Approval roles keep decisions with the right people.
          </p>
          {project.my_roles.includes("product_owner") ? (
            <button disabled={busy} onClick={grantRole}>Give me the {pending.required_role.replaceAll("_", " ")} role</button>
          ) : (
            <p className="muted small">Ask the project's product owner to add you under Project brief → Team and roles.</p>
          )}
        </div>
      )}
    </section>
  );
}
