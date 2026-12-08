"use client";

import { useState } from "react";

import { ResultBadge, StatusBadge } from "@/components/Badges";
import { Empty, ErrorBox, Findings, Section } from "@/components/Common";
import { useProject } from "@/components/ProjectContext";
import { api, formatDate } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { ArtefactDetail, ArtefactSummary, GateResult, ToolInvocation } from "@/lib/types";

export default function BuildPage() {
  const { project, version } = useProject();
  const id = project?.id;
  const changes = useData(async () => {
    if (!id) return [];
    const list = await api.get<ArtefactSummary[]>(`/api/projects/${id}/artefacts?type=SourceChange`);
    return Promise.all(list.map((a) => api.get<ArtefactDetail>(`/api/projects/${id}/artefacts/${a.id}`)));
  }, [id, version]);
  const tools = useData(() => (id ? api.get<ToolInvocation[]>(`/api/projects/${id}/tool-invocations`) : Promise.resolve([])), [id, version]);
  const gates = useData(() => (id ? api.get<GateResult[]>(`/api/projects/${id}/quality-gates`) : Promise.resolve([])), [id, version]);
  const [viewer, setViewer] = useState<{ title: string; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (!project) return null;

  async function showDiff(change: ArtefactDetail) {
    try {
      setViewer({ title: `${change.key} - ${change.content.commit_sha.slice(0, 12)}`, text: await api.text(`/api/projects/${project!.id}/source-changes/${change.id}/diff`) });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function showLog(tool: ToolInvocation) {
    try {
      setViewer({ title: `${tool.tool} ${JSON.stringify(tool.arguments)}`, text: await api.text(`/api/projects/${project!.id}/evidence?key=${encodeURIComponent(tool.output_storage_key!)}`) });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const builds = gates.data?.filter((g) => g.gate === "BUILD") ?? [];
  const sandboxRuns = tools.data?.filter((t) => t.tool === "sandbox.run" || t.tool.startsWith("git.") || t.tool === "template.scaffold" || t.tool === "workspace.apply_changes") ?? [];
  return (
    <>
      <ErrorBox error={error} />
      <Section title="Build status">
        {builds.length ? builds.map((b) => (
          <div key={b.id} className="row"><span>Build gate {formatDate(b.created_at)}</span><ResultBadge ok={b.passed} /></div>
        )) : <Empty>No build has run yet.</Empty>}
        {builds[0] && !builds[0].passed && <Findings findings={builds[0].findings} />}
      </Section>
      <Section title="Code changes (sandbox branch)">
        <p className="muted">Every change is a commit on <code>coworker/increment-{project.increment}</code>; nothing reaches <code>main</code> before the CODE_MERGE approval.</p>
        {changes.data?.length ? (
          <table>
            <thead><tr><th>Key</th><th>Task / defects</th><th>Summary</th><th>Files</th><th>Commit</th><th>Status</th><th /></tr></thead>
            <tbody>
              {changes.data.map((c) => (
                <tr key={c.id}>
                  <td>{c.key}</td><td>{c.content.task_ref ?? (c.content.defect_refs.join(", ") || "-")}</td><td>{c.content.summary}</td>
                  <td>{c.content.files.map((f: { path: string; change_type: string; additions: number; deletions: number }) => (
                    <div key={f.path} className="file"><code>{f.path}</code> <span className="muted">{f.change_type} +{f.additions}/-{f.deletions}</span></div>
                  ))}</td>
                  <td><code>{c.content.commit_sha.slice(0, 10)}</code></td><td><StatusBadge status={c.status} /></td>
                  <td><button className="link" onClick={() => showDiff(c)}>Diff</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <Empty>No code changes yet.</Empty>}
      </Section>
      <Section title="Build and tool log">
        {sandboxRuns.length ? (
          <table className="dense">
            <thead><tr><th>When</th><th>Tool</th><th>Arguments</th><th>Result</th><th>Summary</th><th /></tr></thead>
            <tbody>
              {sandboxRuns.map((t) => (
                <tr key={t.id}>
                  <td className="muted">{formatDate(t.started_at)}</td><td>{t.tool}</td><td><code>{JSON.stringify(t.arguments)}</code></td>
                  <td><ResultBadge ok={t.status === "SUCCEEDED"} label={t.status} /></td><td>{t.summary}</td>
                  <td>{t.output_storage_key && <button className="link" onClick={() => showLog(t)}>Log</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <Empty>No tool activity yet.</Empty>}
      </Section>
      {viewer && (
        <Section title={viewer.title} actions={<button className="link" onClick={() => setViewer(null)}>Close</button>}>
          <pre className="code diff">{viewer.text}</pre>
        </Section>
      )}
    </>
  );
}
