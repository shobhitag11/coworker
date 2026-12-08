"use client";

import { api } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { Traceability } from "@/lib/types";

import { Empty, ErrorBox } from "./Common";

export function TraceabilityMatrix({ projectId, version }: { projectId: string; version: number }) {
  const trace = useData(() => api.get<Traceability>(`/api/projects/${projectId}/traceability`), [projectId, version]);
  if (trace.error) return <ErrorBox error={trace.error} />;
  if (!trace.data) return null;
  if (!trace.data.rows.length) return <Empty>No requirements yet.</Empty>;
  return (
    <>
      <div className="coverage">
        {Object.entries(trace.data.coverage).map(([k, v]) => (
          <div key={k} className="metric"><div className="value">{v === null ? "n/a" : `${v}%`}</div><div className="label">{k.replaceAll("_", " ").replace(" pct", "")}</div></div>
        ))}
      </div>
      <table className="dense">
        <thead><tr><th>Requirement</th><th>Story</th><th>Acceptance criterion</th><th>Tasks</th><th>Source changes</th><th>Test cases ({trace.data.latest_test_execution ?? "not run"})</th></tr></thead>
        <tbody>
          {trace.data.rows.map((r, i) => (
            <tr key={i}>
              <td>{r.requirement}</td><td>{r.story ?? <span className="muted">-</span>}</td><td>{r.acceptance_criterion ?? <span className="muted">-</span>}</td>
              <td>{r.tasks.join(", ") || <span className="muted">-</span>}</td><td>{r.source_changes.join(", ") || <span className="muted">-</span>}</td>
              <td>{r.test_cases.length ? r.test_cases.map((t) => (
                <span key={t} className={`badge ${r.test_outcomes[t] === "passed" ? "tone-ok" : r.test_outcomes[t] === "not run" ? "tone-neutral" : "tone-bad"}`}>{t} {r.test_outcomes[t]}</span>
              )) : <span className="muted">-</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
