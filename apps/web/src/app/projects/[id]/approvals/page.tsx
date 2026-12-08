"use client";

import Link from "next/link";
import { useState } from "react";

import { ResultBadge } from "@/components/Badges";
import { Empty, ErrorBox, Findings, Section } from "@/components/Common";
import { useProject } from "@/components/ProjectContext";
import { api, formatDate } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { Approval } from "@/lib/types";

function Decision({ approval, projectId, onDone }: { approval: Approval; projectId: string; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function decide(decision: string) {
    setBusy(true);
    try {
      await api.post(`/api/projects/${projectId}/approvals/${approval.id}/decision`, { decision, reason: reason || null });
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="decision">
      <ErrorBox error={error} />
      <label>Reason (required to request changes or reject)<textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
      <button disabled={busy || approval.validation_passed === false} onClick={() => decide("APPROVED")}
        title={approval.validation_passed === false ? "Blocking validation findings must be resolved first" : ""}>Approve</button>{" "}
      <button disabled={busy || !reason.trim()} className="secondary" onClick={() => decide("CHANGES_REQUESTED")}>Request changes</button>{" "}
      <button disabled={busy || !reason.trim()} className="danger" onClick={() => decide("REJECTED")}>Reject</button>
    </div>
  );
}

export default function ApprovalsPage() {
  const { project, version, refresh } = useProject();
  const id = project?.id;
  const approvals = useData(() => (id ? api.get<Approval[]>(`/api/projects/${id}/approvals`) : Promise.resolve([])), [id, version]);
  if (!project) return null;
  const pending = approvals.data?.filter((a) => a.status === "PENDING") ?? [];
  const history = approvals.data?.filter((a) => a.status !== "PENDING") ?? [];

  return (
    <>
      <ErrorBox error={approvals.error} />
      <Section title="Awaiting decision">
        {pending.length ? pending.map((a) => (
          <div key={a.id} className="card inner">
            <div className="row"><h3>{a.gate.replaceAll("_", " ")}</h3><span className="muted">requires project role <strong>{a.required_role}</strong></span></div>
            <p>{a.description}</p>
            <p><strong>{a.summary}</strong></p>
            <p>Validation ({a.validation_gate}): <ResultBadge ok={a.validation_passed} /></p>
            <Findings findings={a.validation_findings} />
            <details><summary>{a.snapshot.length} artefact version(s) under review</summary>
              <ul className="columns">{a.snapshot.map((s) => (
                <li key={s.artefact_id}><Link href={`/projects/${project.id}/artefacts/${s.artefact_id}`}>{s.key}</Link> <span className="muted">v{s.version} {s.type}</span></li>
              ))}</ul>
            </details>
            {a.can_decide ? <Decision approval={a} projectId={project.id} onDone={() => { void approvals.reload(); void refresh(); }} />
              : <p className="muted">You do not hold the {a.required_role} role on this project, or work is still running.</p>}
          </div>
        )) : <Empty>No approvals are waiting.</Empty>}
      </Section>
      <Section title="Decision history">
        {history.length ? (
          <table>
            <thead><tr><th>Gate</th><th>Status</th><th>Decided</th><th>Reason</th><th>Requested</th></tr></thead>
            <tbody>
              {history.map((a) => (
                <tr key={a.id}><td>{a.gate}</td><td>{a.status}</td><td className="muted">{formatDate(a.decided_at)}</td>
                  <td>{a.decision_reason ?? "-"}</td><td className="muted">{formatDate(a.created_at)}</td></tr>
              ))}
            </tbody>
          </table>
        ) : <Empty>No decisions yet.</Empty>}
      </Section>
    </>
  );
}
