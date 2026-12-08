"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { api } from "@/lib/api";
import type { Project } from "@/lib/types";

import { Avatar } from "./Avatar";
import { StateBadge } from "./Badges";
import { ErrorBox } from "./Common";
import { useProject } from "./ProjectContext";

const LIFECYCLE = ["DRAFT", "DISCOVERY", "REQUIREMENTS_REVIEW", "REQUIREMENTS_APPROVED", "ARCHITECTURE_REVIEW",
  "ARCHITECTURE_APPROVED", "PLANNING", "DEVELOPMENT", "QA", "RELEASE_REVIEW", "RELEASE_READY"];

const ACTION_LABELS: Record<string, string> = {
  start_discovery: "Start discovery", submit_answers: "Submit answers", revise: "Revise with feedback",
  retry: "Retry failed step", request_change: "Request change", pause: "Pause",
  resume: "Resume", cancel: "Cancel project", close: "Close project", edit_project: "Edit project",
};

export function ProjectHeader() {
  const { project, setProject, error, agents, members, now } = useProject();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState("");
  const [showFeedback, setShowFeedback] = useState(false);

  if (!project) return <ErrorBox error={error} />;
  const base = `/projects/${project.id}`;
  const finished = project.state === "RELEASE_READY" || project.state === "CLOSED"; // the whole bar is complete
  const stage = finished ? LIFECYCLE.length : LIFECYCLE.indexOf(project.state === "BLOCKED" || project.state === "FAILED" || project.state === "CHANGES_REQUESTED"
    ? (project.previous_state ?? project.state) : project.state);

  async function run(action: string) {
    if (action === "request_change") {  // changes to a released version are managed on the Changes tab
      router.push(`${base}/changes`);
      return;
    }
    if (action === "revise" && !showFeedback) {
      setShowFeedback(true);
      return;
    }
    let body: unknown = {};
    if (action === "cancel") {
      const reason = window.prompt("Reason for cancelling the project?");
      if (reason === null) return;
      body = { reason };
    }
    if (action === "revise") body = { feedback };
    setBusy(true);
    setActionError(null);
    try {
      const updated = await api.post<Project>(`/api/projects/${project!.id}/actions/${action.replace("_", "-")}`, body);
      setProject(updated);
      setShowFeedback(false);
      setFeedback("");
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="project-header">
      <div className="row">
        <div>
          <div className="muted">{project.key}</div>
          <h1>{project.name}</h1>
        </div>
        <div className="actions">
          <StateBadge state={project.state} />
          {project.paused && <span className="badge tone-warn">PAUSED</span>}
          {project.accelerator && (
            <span className="badge tone-info" title="This use case matches a recorded sample build. Model answers are replayed; tests, builds and checks run for real.">
              PRE-BUILT ACCELERATOR
            </span>
          )}
          <span className="badge tone-neutral">{project.autonomy === "autonomous" ? "AUTONOMOUS" : "SUPERVISED"}</span>
          {project.available_actions.map((a) => (
            <button key={a} disabled={busy} className={a === "cancel" ? "danger" : a === "pause" ? "secondary" : ""}
              onClick={() => run(a)}>{ACTION_LABELS[a] ?? a}</button>
          ))}
        </div>
      </div>
      <Link href={`${base}/team`} className="team-strip" title="Open the team">
        <span className="muted small">On this project</span>
        {agents.length > 0 ? agents.map((a) => (
          <Avatar key={a.id} name={`${a.name} - ${a.role}`} agentKey={a.key} size={30} active={now?.active_agent_keys.includes(a.key)} />
        )) : <span className="muted small">AI personas appear here once the build starts</span>}
        {members.length > 0 && <span className="strip-sep" />}
        {[...new Map(members.map((m) => [m.user.id, m.user])).values()].map((u) => (
          <Avatar key={u.id} name={`${u.display_name} - ${u.email}`} agentKey={u.id.slice(0, 2)} size={30} kind="person" />
        ))}
        <span className="muted small">
          {agents.length} AI personas{now?.active_agent_keys.length ? `, ${now.active_agent_keys.length} working now` : ""}
          {" · "}{new Set(members.map((m) => m.user.id)).size} people
        </span>
      </Link>
      <ol className="lifecycle" aria-label="Project progress">
        {LIFECYCLE.map((s, i) => (
          <li key={s} className={`${i < stage ? "done" : i === stage ? "current" : ""} ${finished && i === stage - 1 ? "final" : ""}`}
            title={s.replaceAll("_", " ")}>
            <span className="lc-label">{(finished ? project.state : s).replaceAll("_", " ").toLowerCase()}</span>
          </li>
        ))}
      </ol>
      {project.status_reason && (
        <p className={`notice ${project.state === "FAILED" ? "bad" : "warn"}`}>
          <strong>{project.state.replaceAll("_", " ")}:</strong> {project.status_reason}
          {project.pending_revision_gate && <> (gate {project.pending_revision_gate})</>}
        </p>
      )}
      {project.active_job && (
        <p className="notice info">
          <span className="spinner" /> {project.active_job.job_type} job {project.active_job.status.toLowerCase()}
          {project.paused ? " - project paused; it will start when resumed" : ""} (attempt {project.active_job.attempts}/{project.active_job.max_attempts})
        </p>
      )}
      {showFeedback && (
        <div className="card">
          <label>Feedback for the revision
            <textarea rows={3} value={feedback} onChange={(e) => setFeedback(e.target.value)} />
          </label>
          <button disabled={busy || feedback.trim().length < 3} onClick={() => run("revise")}>Start revision</button>{" "}
          <button className="secondary" onClick={() => setShowFeedback(false)}>Close</button>
        </div>
      )}
      <ErrorBox error={actionError} />
    </div>
  );
}

export type { Project };
