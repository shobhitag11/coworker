"use client";

import Link from "next/link";

import { ResultBadge, StatusBadge } from "@/components/Badges";
import { Empty, Section } from "@/components/Common";
import { useProject } from "@/components/ProjectContext";
import { api, formatDate } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { AgentExecution, ArtefactDetail, ArtefactSummary, AuditEvent, Job } from "@/lib/types";

export default function ActivityPage() {
  const { project, version } = useProject();
  const id = project?.id;
  const jobs = useData(() => (id ? api.get<Job[]>(`/api/projects/${id}/jobs`) : Promise.resolve([])), [id, version]);
  const sourceChanges = useData(async () => {
    if (!id) return [];
    const changes = await api.get<ArtefactSummary[]>(`/api/projects/${id}/artefacts?type=SourceChange`);
    return Promise.all(changes.map((change) => api.get<ArtefactDetail>(`/api/projects/${id}/artefacts/${change.id}`)));
  }, [id, version]);
  const executions = useData(() => (id ? api.get<AgentExecution[]>(`/api/projects/${id}/agent-executions`) : Promise.resolve([])), [id, version]);
  const audit = useData(() => (id ? api.get<AuditEvent[]>(`/api/projects/${id}/audit?limit=500`) : Promise.resolve([])), [id, version]);
  if (!project) return null;
  const changeRequests = (jobs.data ?? []).filter((job) => job.job_type === "development" && typeof job.payload.feedback === "string");
  return (
    <>
      <Section title="Change register">
        <p className="muted">Each requested modification is retained as a delivery ticket, linked to its increment, branch and resulting commits. Released code is never edited in place.</p>
        {changeRequests.length || sourceChanges.data?.length ? (
          <table className="dense">
            <thead><tr><th>Ticket / change</th><th>Increment</th><th>Request or summary</th><th>Branch / commit</th><th>Status</th><th>Evidence</th></tr></thead>
            <tbody>
              {changeRequests.map((job) => (
                <tr key={job.id}>
                  <td><code>CR-{job.id.slice(0, 8).toUpperCase()}</code></td>
                  <td>{job.payload.change_increment ? String(job.payload.change_increment) : (job.payload.gate === "POST_RELEASE_CHANGE" ? "Post-release" : "Review revision")}</td>
                  <td>{String(job.payload.feedback)}</td>
                  <td><code>coworker/increment-{job.payload.change_increment ? String(job.payload.change_increment) : project.increment}</code></td>
                  <td><ResultBadge ok={job.status === "SUCCEEDED" ? true : job.status === "FAILED" ? false : null} label={job.status} /></td>
                  <td className="muted">Created {formatDate(job.created_at)}</td>
                </tr>
              ))}
              {sourceChanges.data?.map((change) => (
                <tr key={change.id}>
                  <td><Link href={`/projects/${project.id}/artefacts/${change.id}`}>{change.key}</Link></td>
                  <td>{change.content.branch?.match(/increment-(\d+)/)?.[1] ?? "-"}</td>
                  <td>{change.content.summary}</td>
                  <td><code>{change.content.branch}</code><br /><code>{String(change.content.commit_sha).slice(0, 12)}</code></td>
                  <td><StatusBadge status={change.status} /></td>
                  <td>{change.content.task_ref ?? change.content.defect_refs?.join(", ") ?? "Change evidence"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <Empty>No change requests or code changes yet.</Empty>}
      </Section>
      <Section title="Workflow jobs">
        {jobs.data?.length ? (
          <table className="dense">
            <thead><tr><th>Created</th><th>Job</th><th>Status</th><th>Attempts</th><th>Error</th></tr></thead>
            <tbody>{jobs.data.map((j) => (
              <tr key={j.id}><td className="muted">{formatDate(j.created_at)}</td><td>{j.job_type}</td>
                <td><ResultBadge ok={j.status === "SUCCEEDED" ? true : j.status === "FAILED" ? false : null} label={j.status} /></td>
                <td>{j.attempts}/{j.max_attempts}</td><td className="muted">{j.last_error}</td></tr>
            ))}</tbody>
          </table>
        ) : <Empty>No jobs yet.</Empty>}
      </Section>
      <Section title="Agent executions">
        <p className="muted">Every model call with its prompt template version, provider, model and token usage (README section 5.4).</p>
        {executions.data?.length ? (
          <table className="dense">
            <thead><tr><th>When</th><th>Capability</th><th>Template</th><th>Provider / model</th><th>Status</th><th>Tokens (in/out)</th><th>Latency</th><th>Outputs</th></tr></thead>
            <tbody>{executions.data.map((e) => (
              <tr key={e.id}><td className="muted">{formatDate(e.started_at)}</td><td>{e.capability}</td>
                <td><code>{e.template_id}@{e.template_version}</code></td><td>{e.provider} / {e.model}</td>
                <td><ResultBadge ok={e.status === "SUCCEEDED"} label={e.status} />{e.error && <div className="muted">{e.error}</div>}</td>
                <td>{e.prompt_tokens}/{e.completion_tokens}</td><td>{e.latency_ms} ms</td>
                <td className="muted">{e.output_refs.map((r) => r.key).filter(Boolean).slice(0, 8).join(", ")}{e.output_refs.length > 8 ? " ..." : ""}</td></tr>
            ))}</tbody>
          </table>
        ) : <Empty>No model calls yet.</Empty>}
      </Section>
      <Section title="Audit trail">
        {audit.data?.length ? (
          <table className="dense">
            <thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Entity</th><th>Details</th></tr></thead>
            <tbody>{audit.data.map((a) => (
              <tr key={a.id}><td className="muted">{formatDate(a.created_at)}</td><td>{a.actor_type}:{a.actor_id.slice(0, 18)}</td>
                <td><code>{a.action}</code></td><td>{a.entity_type}</td>
                <td className="details">{JSON.stringify(a.details)}</td></tr>
            ))}</tbody>
          </table>
        ) : <Empty>No events.</Empty>}
      </Section>
    </>
  );
}
