"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { ApprovalPanel } from "@/components/ApprovalPanel";
import { ErrorBox } from "@/components/Common";
import { LiveTeam } from "@/components/LiveTeam";
import { useProject } from "@/components/ProjectContext";
import { api, formatDate } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { BuildEvent, DownloadStatus, PreviewState } from "@/lib/types";

const STAGES: [string, string][] = [
  ["team_formation", "Team"],
  ["discovery", "Discovery"], ["business_analysis", "Requirements"], ["architecture", "Architecture"],
  ["planning", "Plan"], ["development", "Engineering"], ["qa", "Testing"], ["documentation", "Docs"],
  ["release_packaging", "Release"],
];

const ICONS: Record<string, string> = {
  stage: "▶", info: "ℹ", agent: "◆", thought: "…", task: "☐", file: "✎", command: "$", commit: "⎇", test: "✓",
  gate: "⚑", approval: "✔", success: "★", warning: "!", error: "✖", preview: "↗", team: "☻", ticket: "▤", review: "☑", read: "◌",
};

function stageStatus(events: BuildEvent[], projectState: string) {
  const started = new Set(events.filter((e) => e.kind === "stage" && e.data.started).map((e) => e.stage));
  const last = [...events].reverse().find((e) => e.kind === "stage" && e.data.started)?.stage ?? null;
  const done = projectState === "RELEASE_READY" || projectState === "CLOSED";
  return STAGES.map(([key, label]) => ({
    key, label,
    status: done ? "done" : key === last ? "current" : started.has(key) ? "done" : "todo",
  }));
}

export default function LivePage() {
  const { project, refresh, version } = useProject();
  const [events, setEvents] = useState<BuildEvent[]>([]);
  const [preview, setPreview] = useState<PreviewState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [follow, setFollow] = useState(true);
  const cursor = useRef(0);
  const feed = useRef<HTMLDivElement>(null);
  const id = project?.id;
  const active = Boolean(project?.active_job);
  const download = useData(() => (id ? api.get<DownloadStatus>(`/api/projects/${id}/download-status`) : Promise.resolve(null)),
    [id, project?.state, project?.active_job?.id, version]);

  // Poll the event feed: every second while work is running, otherwise once.
  useEffect(() => {
    if (!id) return;
    let stopped = false;
    async function poll() {
      try {
        const batch = await api.get<BuildEvent[]>(`/api/projects/${id}/events?after=${cursor.current}`);
        if (batch.length && !stopped) {
          cursor.current = batch[batch.length - 1].id;
          setEvents((prev) => [...prev, ...batch]);
          if (batch.some((e) => ["preview", "success", "error", "approval"].includes(e.kind))) void refresh();
        }
      } catch (e) {
        if (!stopped) setError(e instanceof Error ? e.message : String(e));
      }
    }
    void poll();
    if (!active) return () => { stopped = true; };
    const timer = window.setInterval(poll, 1000);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [id, active, refresh]);

  useEffect(() => {
    if (!id) return;
    api.get<PreviewState>(`/api/projects/${id}/preview`).then(setPreview).catch(() => setPreview(null));
  }, [id, events.length]);

  useEffect(() => {
    if (follow && feed.current) feed.current.scrollTop = feed.current.scrollHeight;
  }, [events, follow]);

  if (!project) return null;
  const stages = stageStatus(events, project.state);
  const files = new Set(events.filter((e) => e.kind === "file" && e.data.path).map((e) => String(e.data.path)));
  const tests = [...events].reverse().find((e) => e.kind === "test");
  const released = ["RELEASE_READY", "CLOSED"].includes(project.state);
  const latest = [...events].reverse().find((e) => !["thought", "command"].includes(e.kind));

  async function startPreview() {
    setBusy(true);
    setError(null);
    try {
      setPreview(await api.post<PreviewState>(`/api/projects/${project!.id}/preview`));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function stopPreview() {
    setPreview(await api.del(`/api/projects/${project!.id}/preview`).then(() => ({ running: false, url: null })));
  }

  return (
    <div className="live">
      <ErrorBox error={error} />
      <ApprovalPanel />
      <ol className="stages">
        {stages.map((s) => <li key={s.key} className={s.status}>{s.status === "current" && active && <span className="spinner" />}{s.label}</li>)}
      </ol>

      <LiveTeam />

      <div className="live-grid">
        <section className="card feed-card">
          <div className="row">
            <h2>Live activity</h2>
            <label className="check"><input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} /> follow</label>
          </div>
          {latest && active && <p className="now"><span className="spinner" /> {latest.message}</p>}
          <div className="feed" ref={feed}>
            {events.length === 0 && <p className="muted">Waiting for the co-worker to start...</p>}
            {events.map((e) => (
              <div key={e.id} className={`event kind-${e.kind}`}>
                <span className="icon">{ICONS[e.kind] ?? "·"}</span>
                <span className="time">{new Date(e.created_at).toLocaleTimeString()}</span>
                <span className="msg">{e.message}</span>
                {e.kind === "command" && typeof e.data.output === "string" && e.data.ok === false && (
                  <details><summary>output</summary><pre className="code">{e.data.output}</pre></details>
                )}
                {e.kind === "info" && Array.isArray(e.data.stories) && (
                  <details><summary>details</summary><ul>{(e.data.stories as string[]).map((s) => <li key={s}>{s}</li>)}</ul></details>
                )}
                {e.kind === "info" && Array.isArray(e.data.tasks) && (
                  <details open><summary>tasks</summary><ul>{(e.data.tasks as string[]).map((s) => <li key={s}>{s}</li>)}</ul></details>
                )}
                {e.kind === "info" && Array.isArray(e.data.endpoints) && (
                  <details><summary>API</summary><ul>{(e.data.endpoints as string[]).map((s) => <li key={s}><code>{s}</code></li>)}</ul></details>
                )}
                {e.kind === "gate" && Array.isArray(e.data.blocking) && (e.data.blocking as string[]).length > 0 && (
                  <details><summary>findings</summary><ul>{(e.data.blocking as string[]).map((s, i) => <li key={i}>{s}</li>)}</ul></details>
                )}
              </div>
            ))}
          </div>
        </section>

        <aside>
          <section className="card">
            <h2>Application</h2>
            {preview?.running && preview.url ? (
              <>
                <p className="ok-text">Running at <a href={preview.url} target="_blank" rel="noreferrer">{preview.url}</a></p>
                <div className="row">
                  <a className="button" href={preview.url} target="_blank" rel="noreferrer">Open app</a>
                  <button className="secondary" onClick={stopPreview}>Stop</button>
                </div>
              </>
            ) : released ? (
              <button disabled={busy} onClick={startPreview}>{busy ? "Starting..." : "Start preview"}</button>
            ) : (
              <p className="muted">{project.autonomy === "autonomous"
              ? "The app starts automatically when the build is released."
              : "After you approve the release, choose Start preview."}</p>
            )}
            <hr />
            <h3 className="small-h">Run it on your computer</h3>
            <p className="muted small">
              Download the application with one-click launchers. Unzip, then double-click <code>run.bat</code> (Windows) or
              <code> run.command</code> (macOS), or run <code>./run.sh</code> (Linux). It needs Python and Node.js (no Docker) and
              opens in your browser.
            </p>
            <button disabled={!download.data?.ready}
              title={download.data?.ready ? "Download the tested, released code" : "Available when the build finishes successfully"}
              onClick={() => api.download(`/api/projects/${project.id}/download`, `${project.key.toLowerCase()}.zip`).catch((e) => setError(String(e)))}>
              Download &amp; run locally (.zip)
            </button>
            {download.data?.ready ? (
              <p className="ok-text small">Version {download.data.version}: released, all tests and quality checks passed.</p>
            ) : (
              <div className="notice warn small">
                <strong>Download is locked until the build goes smoothly.</strong>
                <ul>{(download.data?.reasons ?? ["Checking..."]).map((r) => <li key={r}>{r}</li>)}</ul>
                {(download.data?.released_versions.length ?? 0) > 0 && (
                  <>Earlier versions can still be downloaded on the <Link href={`/projects/${project.id}/changes`}>Changes</Link> tab.</>
                )}
              </div>
            )}
            {released && (
              <>
                <hr />
                <h3 className="small-h">Found a bug? Want it better?</h3>
                <p className="muted small">Tell the AI team. It finds the cause, fixes or improves the code, tests it and gives you a new version.</p>
                <div className="row">
                  <Link className="button" href={`/projects/${project.id}/changes?kind=defect_fix`}>Report a bug</Link>
                  <Link className="button secondary-link" href={`/projects/${project.id}/changes?kind=code_improvement`}>Improve the code</Link>
                </div>
              </>
            )}
          </section>
          <section className="card">
            <h2>Progress</h2>
            <dl className="kv small">
              <dt>Mode</dt><dd>{project.autonomy === "autonomous" ? "Autonomous" : "Supervised (approval at each gate)"}</dd>
              <dt>State</dt><dd>{project.state.replaceAll("_", " ")}</dd>
              <dt>Files written</dt><dd>{files.size}</dd>
              <dt>Latest tests</dt><dd>{tests ? tests.message.replace("Tests: ", "") : "-"}</dd>
              <dt>Events</dt><dd>{events.length}</dd>
              <dt>Started</dt><dd>{formatDate(project.created_at)}</dd>
            </dl>
          </section>
        </aside>
      </div>
      {preview?.running && preview.url && (
        <section className="card">
          <div className="row"><h2>Preview</h2><a href={preview.url} target="_blank" rel="noreferrer">open in new tab</a></div>
          <iframe className="preview-frame" src={preview.url} title="Generated application preview" />
        </section>
      )}
    </div>
  );
}
