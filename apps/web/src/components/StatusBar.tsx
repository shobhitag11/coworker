"use client";

import Link from "next/link";

import { Avatar } from "./Avatar";
import { useProject } from "./ProjectContext";

const JOB_LABEL: Record<string, string> = {
  team_formation: "Designing the delivery team", discovery: "Reading the use case", requirements: "Writing requirements",
  architecture: "Designing the architecture", planning: "Planning the delivery", development: "Building the application",
  qa: "Testing the application", documentation: "Writing documentation", release_packaging: "Packaging the release",
  change_analysis: "Analysing the change",
};

/** Always-visible bar: what is being worked on, by whom, and what the project is waiting for. */
export function StatusBar() {
  const { project, now, agents } = useProject();
  if (!project) return null;
  const base = `/projects/${project.id}`;
  const working = now?.working ?? [];
  const waiting = project.pending_approvals > 0;
  const job = project.active_job;
  const terminal = ["CLOSED", "CANCELLED"].includes(project.state);
  const tone = project.state === "FAILED" || project.state === "BLOCKED" ? "bad" : waiting ? "wait" : job || working.length ? "busy" : "idle";

  return (
    <div className={`status-bar tone-${tone}`} role="status" aria-live="polite">
      <div className="sb-state">
        <span className={`sb-dot ${job || working.length ? "pulse" : ""}`} />
        {tone === "bad" ? <strong>Needs attention</strong>
          : waiting ? <Link href={`${base}/approvals`}><strong>Waiting for your approval ({project.pending_approvals})</strong></Link>
          : job ? <strong>{JOB_LABEL[job.job_type] ?? job.job_type.replaceAll("_", " ")}</strong>
          : working.length > 0 ? <strong>Team at work</strong>
          : terminal ? <strong>Project {project.state.toLowerCase()}</strong>
          : <strong>Idle</strong>}
      </div>
      <div className="sb-work">
        {working.length > 0 ? working.slice(0, 4).map((w) => (
          <Link key={w.ticket_key} href={`${base}/tickets/${w.ticket_key}`} className="sb-item" title={`${w.ticket_status.replace("_", " ")} - ${w.ticket_title}`}>
            {w.agent && <Avatar name={w.agent.name} agentKey={w.agent.key} size={22} active />}
            <span className="sb-who">{w.agent?.name ?? "Unassigned"}</span>
            <span className="sb-role">{w.agent?.role}</span>
            <span className="sb-ticket">{w.ticket_key}</span>
            <span className="sb-title">{w.ticket_title}</span>
          </Link>
        )) : <span className="sb-muted">{agents.length ? "No ticket is being worked on right now." : "The AI team is created when the build starts."}</span>}
        {[4, 3, 2, 1].map((shown) => working.length > shown && (
          <Link key={shown} href={`${base}/board`} className={`sb-more sb-more-${shown}`}>+{working.length - shown} more</Link>
        ))}
      </div>
      <div className="sb-last" title={now?.last_event ?? ""}>{now?.last_event}</div>
    </div>
  );
}
