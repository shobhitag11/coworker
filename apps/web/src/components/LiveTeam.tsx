"use client";

import Link from "next/link";

import { Avatar } from "./Avatar";
import { CAPABILITY_LABEL } from "./TeamRoster";
import { useProject } from "./ProjectContext";

/** The AI team on the Live page: each persona appears as it is created, and shows what it is doing right now. */
export function LiveTeam() {
  const { project, agents, now } = useProject();
  if (!project || project.state === "DRAFT") return null;
  const busy = new Map((now?.working ?? []).filter((w) => w.agent).map((w) => [w.agent!.key, w]));

  if (!agents.length) {
    return (
      <section className="card lt-card">
        <div className="row"><h2>Your AI team</h2></div>
        <p className="muted"><span className="spinner" /> The Delivery Lead is reading your use case and creating the team it needs…</p>
        <div className="lt-grid">
          {[0, 1, 2, 3, 4, 5].map((i) => <div key={i} className="lt-member skeleton" aria-hidden />)}
        </div>
      </section>
    );
  }
  return (
    <section className="card lt-card">
      <div className="row">
        <h2>Your AI team <span className="lt-count">{agents.length}</span></h2>
        <Link href={`/projects/${project.id}/team`}>Roles and details →</Link>
      </div>
      <p className="muted small">AI agents created for this use case. Each one owns a part of the build and works through its tickets.</p>
      <div className="lt-grid">
        {agents.map((agent, i) => {
          const work = busy.get(agent.key);
          const done = agent.workload.DONE ?? 0;
          const total = Object.values(agent.workload).reduce((x, y) => x + y, 0);
          return (
            <div key={agent.key} className={`lt-member ${work ? "working" : ""}`} style={{ animationDelay: `${Math.min(i, 8) * 90}ms` }}>
              <Avatar name={agent.name} agentKey={agent.key} size={44} active={Boolean(work)} />
              <div className="lt-who">
                <strong>{agent.name}</strong>
                <span className="lt-role">{agent.role}</span>
                <span className="lt-tag">{CAPABILITY_LABEL[agent.capability] ?? agent.capability}</span>
              </div>
              <div className="lt-status">
                {work ? <><span className="spinner" /> <b>{work.ticket_key}</b> {work.ticket_title}</>
                  : total && done === total ? <span className="ok-text">✓ {done} of {total} tickets done</span>
                  : total ? <span className="muted">{done} of {total} tickets done</span>
                  : <span className="muted">Ready</span>}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
