"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";

import { Avatar } from "@/components/Avatar";
import { Empty, ErrorBox } from "@/components/Common";
import { useProject } from "@/components/ProjectContext";
import { TicketPanel, TicketStatusBadge } from "@/components/TicketPanel";
import { api } from "@/lib/api";
import { COLUMNS, PRIORITY_LABEL, TYPE_ICON } from "@/lib/ticketing";
import { useData } from "@/lib/useData";
import type { Agent, TicketSummary } from "@/lib/types";

const PHASES = ["discovery", "requirements", "design", "planning", "build", "testing", "release", "change"];

function Board() {
  const { project, version } = useProject();
  const params = useSearchParams();
  const id = project?.id;
  const [agent, setAgent] = useState(params.get("agent") ?? "");
  const [phase, setPhase] = useState("");
  const [increment, setIncrement] = useState("");
  const [query, setQuery] = useState("");
  const [showEpics, setShowEpics] = useState(false);
  const [view, setView] = useState<"board" | "list">("board");
  const [open, setOpen] = useState<string | null>(null);

  const tickets = useData(() => (id ? api.get<TicketSummary[]>(`/api/projects/${id}/tickets`) : Promise.resolve([])), [id, version]);
  const team = useData(() => (id ? api.get<Agent[]>(`/api/projects/${id}/team`) : Promise.resolve([])), [id]);

  const visible = useMemo(() => (tickets.data ?? []).filter((t) =>
    (showEpics || t.type !== "epic") && (!agent || t.assignee?.key === agent) && (!phase || t.phase === phase)
    && (!increment || String(t.increment) === increment)
    && (!query || `${t.key} ${t.title}`.toLowerCase().includes(query.toLowerCase()))), [tickets.data, agent, phase, increment, query, showEpics]);
  if (!project) return null;
  const canEdit = project.my_roles.some((r) => ["product_owner", "contributor", "technical_lead", "engineer", "architect", "qa", "release_owner"].includes(r));
  const increments = [...new Set((tickets.data ?? []).map((t) => t.increment))].sort();
  const done = visible.filter((t) => t.status === "DONE" && t.type !== "epic").length;
  const total = visible.filter((t) => t.type !== "epic").length;

  const card = (t: TicketSummary) => (
    <button key={t.key} className={`tcard ${open === t.key ? "selected" : ""}`} onClick={() => setOpen(t.key)}>
      <div className="tcard-top"><span className={`type-icon type-${t.type}`} title={t.type}>{TYPE_ICON[t.type]}</span><span className="tkey">{t.key}</span>
        <span className={`priority p-${t.priority}`}>{PRIORITY_LABEL[t.priority]}</span></div>
      <div className="ttitle">{t.title}</div>
      <div className="tcard-bottom">
        <span className="chip-static">{t.phase}</span>
        {t.increment > 1 && <span className="chip-static change">v0.{t.increment}</span>}
        {t.commit_count > 0 && <span className="muted" title="Linked commits">⎇ {t.commit_count}</span>}
        {t.comment_count > 0 && <span className="muted" title="Comments">💬 {t.comment_count}</span>}
        <span className="spacer" />
        {t.assignee && <Avatar name={t.assignee.name} agentKey={t.assignee.key} size={22} />}
      </div>
    </button>
  );

  return (
    <div className={`board-layout ${open ? "with-panel" : ""}`}>
      <div className="board-main">
        <div className="board-toolbar">
          <input placeholder="Search tickets" value={query} onChange={(e) => setQuery(e.target.value)} />
          <select value={agent} onChange={(e) => setAgent(e.target.value)} aria-label="Assignee">
            <option value="">All assignees</option>
            {team.data?.map((a) => <option key={a.key} value={a.key}>{a.name}</option>)}
          </select>
          <select value={phase} onChange={(e) => setPhase(e.target.value)} aria-label="Phase">
            <option value="">All phases</option>{PHASES.map((p) => <option key={p}>{p}</option>)}
          </select>
          {increments.length > 1 && (
            <select value={increment} onChange={(e) => setIncrement(e.target.value)} aria-label="Version">
              <option value="">All versions</option>{increments.map((n) => <option key={n} value={n}>Version 0.{n}.0</option>)}
            </select>
          )}
          <label className="check"><input type="checkbox" checked={showEpics} onChange={(e) => setShowEpics(e.target.checked)} /> Epics</label>
          <div className="seg">
            <button className={view === "board" ? "active" : ""} onClick={() => setView("board")}>Board</button>
            <button className={view === "list" ? "active" : ""} onClick={() => setView("list")}>List</button>
          </div>
          <button className="secondary" onClick={() => api.download(`/api/projects/${project.id}/tickets/export.csv`, `${project.key.toLowerCase()}-tickets.csv`)}>Export CSV</button>
        </div>
        <div className="progress-line" title={`${done} of ${total} done`}><span style={{ width: `${total ? (100 * done) / total : 0}%` }} /></div>
        <p className="muted small">{done} of {total} tickets done{agent || phase || query ? " (filtered)" : ""}</p>
        <ErrorBox error={tickets.error} />
        {!tickets.data?.length ? <Empty>{project.state === "DRAFT" ? "The board is created when the build starts." : "The Delivery Lead is preparing the backlog..."}</Empty>
          : view === "board" ? (
            <div className="kanban" style={{ gridTemplateColumns: COLUMNS.map((col) =>
              visible.some((t) => t.status === col.status) ? "minmax(228px, 1fr)" : "140px").join(" ") }}>
              {COLUMNS.map((col) => {
                const items = visible.filter((t) => t.status === col.status);
                return (
                  <section key={col.status} className={`kcol ${items.length ? "" : "kcol-empty"}`}>
                    <header><span>{col.label}</span><span className="count-pill">{items.length}</span></header>
                    <div className="kcol-body">{items.map(card)}{items.length === 0 && <p className="muted small">-</p>}</div>
                  </section>
                );
              })}
            </div>
          ) : (
            <table className="dense">
              <thead><tr><th>Key</th><th>Type</th><th>Title</th><th>Status</th><th>Priority</th><th>Assignee</th><th>Phase</th></tr></thead>
              <tbody>
                {visible.map((t) => (
                  <tr key={t.key} className="clickable" onClick={() => setOpen(t.key)}>
                    <td>{t.key}</td><td>{TYPE_ICON[t.type]} {t.type}</td><td>{t.title}</td><td><TicketStatusBadge status={t.status} /></td>
                    <td>{PRIORITY_LABEL[t.priority]}</td><td>{t.assignee?.name ?? "-"}</td><td>{t.phase}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
      </div>
      {open && (
        <aside className="board-panel">
          <TicketPanel projectId={project.id} ticketKey={open} canEdit={canEdit} onClose={() => setOpen(null)} onChanged={() => void tickets.reload()} />
        </aside>
      )}
    </div>
  );
}

export default function BoardPage() {
  return <Suspense fallback={<p className="muted">Loading board...</p>}><Board /></Suspense>;
}
