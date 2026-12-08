"use client";

import Link from "next/link";
import { useState } from "react";

import { api, formatDate } from "@/lib/api";
import { PRIORITY_LABEL, TYPE_ICON } from "@/lib/ticketing";
import { useData } from "@/lib/useData";
import type { Agent, TicketDetail } from "@/lib/types";

import { Avatar } from "./Avatar";
import { ErrorBox } from "./Common";
import { Markdown } from "./Markdown";

export function TicketStatusBadge({ status }: { status: string }) {
  return <span className={`ticket-status ts-${status.toLowerCase()}`}>{status.replaceAll("_", " ")}</span>;
}

const FIELD_LABELS: Record<string, string> = { status: "Status", assignee: "Assignee", priority: "Priority", commit: "Commit", created: "Created" };

/** Full ticket view: description, approach, definition of done, relations, commits, comments and change log. */
export function TicketPanel({ projectId, ticketKey, onChanged, onClose, canEdit }: {
  projectId: string; ticketKey: string; onChanged?: () => void; onClose?: () => void; canEdit: boolean;
}) {
  const ticket = useData(() => api.get<TicketDetail>(`/api/projects/${projectId}/tickets/${ticketKey}`), [projectId, ticketKey]);
  const team = useData(() => api.get<Agent[]>(`/api/projects/${projectId}/team`), [projectId]);
  const [comment, setComment] = useState("");
  const [tab, setTab] = useState<"comments" | "history">("comments");
  const [error, setError] = useState<string | null>(null);

  async function send(path: string, method: "post" | "patch", body: unknown) {
    try {
      const updated = method === "post" ? await api.post<TicketDetail>(path, body) : await api.patch<TicketDetail>(path, body);
      ticket.setData(updated);
      setError(null);
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const t = ticket.data;
  if (!t) return <div className="ticket-panel"><ErrorBox error={ticket.error} /><p className="muted">Loading ticket...</p></div>;
  const base = `/api/projects/${projectId}/tickets/${t.key}`;

  return (
    <div className="ticket-panel">
      <div className="row">
        <div className="ticket-key"><span className={`type-icon type-${t.type}`}>{TYPE_ICON[t.type]}</span> {t.key}
          {t.parent_key && <span className="muted"> in {t.parent_key}</span>}</div>
        {onClose && <button className="link" onClick={onClose} aria-label="Close ticket">Close ✕</button>}
      </div>
      <h2 className="ticket-title">{t.title}</h2>
      <div className="ticket-meta">
        <TicketStatusBadge status={t.status} />
        <span className={`priority p-${t.priority}`}>{PRIORITY_LABEL[t.priority] ?? t.priority}</span>
        <span className="chip-static">{t.phase}</span>
        <span className="chip-static">Increment {t.increment}</span>
        {t.labels.filter((l) => l !== t.phase).map((l) => <span key={l} className="chip-static">{l}</span>)}
      </div>
      <ErrorBox error={error} />

      <dl className="kv small">
        <dt>Assignee</dt>
        <dd>
          {t.assignee ? <span className="who"><Avatar name={t.assignee.name} agentKey={t.assignee.key} size={22} /> {t.assignee.name} <span className="muted">{t.assignee.role}</span></span> : "Unassigned"}
          {canEdit && team.data && (
            <select className="inline-select" value={t.assignee?.key ?? ""} onChange={(e) => send(base, "patch", { assignee: e.target.value })}>
              <option value="">Unassigned</option>
              {team.data.map((a) => <option key={a.key} value={a.key}>{a.name} - {a.role}</option>)}
            </select>
          )}
        </dd>
        <dt>Priority</dt>
        <dd>{canEdit ? (
          <select className="inline-select" value={t.priority} onChange={(e) => send(base, "patch", { priority: e.target.value })}>
            {Object.entries(PRIORITY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>) : PRIORITY_LABEL[t.priority]}</dd>
        <dt>Reporter</dt><dd>{t.reporter}</dd>
        <dt>Created</dt><dd>{formatDate(t.created_at)}{t.done_at && <> &middot; done {formatDate(t.done_at)}</>}</dd>
      </dl>

      {t.description && <section><h4>Description</h4><p className="pre">{t.description}</p></section>}
      {t.approach && <section><h4>How it will be done</h4><p className="pre">{t.approach}</p></section>}
      {t.definition_of_done.length > 0 && (
        <section><h4>Definition of done</h4>
          <ul className="dod">{t.definition_of_done.map((d, i) => <li key={i} className={t.status === "DONE" ? "met" : ""}>{d}</li>)}</ul></section>
      )}
      {t.blocked_by.length > 0 && (
        <section><h4>Depends on</h4>
          <ul>{t.blocked_by.map((b) => <li key={b.key}><Link href={`/projects/${projectId}/tickets/${b.key}`}>{b.key}</Link> {b.title} <TicketStatusBadge status={b.status} /></li>)}</ul></section>
      )}
      {t.children.length > 0 && (
        <section><h4>Work items ({t.children.filter((c) => c.status === "DONE").length}/{t.children.length} done)</h4>
          <ul>{t.children.map((c) => <li key={c.key}><Link href={`/projects/${projectId}/tickets/${c.key}`}>{c.key}</Link> {c.title} <TicketStatusBadge status={c.status} /></li>)}</ul></section>
      )}
      {t.commits.length > 0 && (
        <section><h4>Code changes</h4>
          <ul>{t.commits.map((c) => <li key={c.sha}><code>{c.key}</code> <code>{c.sha.slice(0, 10)}</code> {c.summary}</li>)}</ul></section>
      )}
      {t.artefact_refs.length > 0 && (
        <section><h4>Linked artefacts</h4><p>{t.artefact_refs.map((r) => <span className="chip-static" key={`${r.type}${r.key}`}>{r.key}</span>)}</p></section>
      )}

      <div className="mini-tabs" role="tablist">
        <button role="tab" aria-selected={tab === "comments"} className={tab === "comments" ? "active" : ""} onClick={() => setTab("comments")}>Comments ({t.comments.length})</button>
        <button role="tab" aria-selected={tab === "history"} className={tab === "history" ? "active" : ""} onClick={() => setTab("history")}>Change log ({t.events.length})</button>
      </div>
      {tab === "comments" ? (
        <div className="thread">
          {t.comments.map((c) => (
            <div key={c.id} className={`comment kind-${c.kind}`}>
              <Avatar name={c.author_name} agentKey={c.author_ref ?? undefined} size={26} />
              <div className="comment-body">
                <div className="comment-head"><strong>{c.author_name}</strong>
                  <span className="muted"> {c.author_type === "agent" ? "AI agent" : c.author_type === "user" ? "user" : "platform"}{c.kind !== "comment" ? ` · ${c.kind}` : ""} · {formatDate(c.created_at)}</span></div>
                <Markdown source={c.body} />
              </div>
            </div>
          ))}
          {t.comments.length === 0 && <p className="muted">No comments yet.</p>}
          {canEdit && (
            <div className="comment-form">
              <textarea rows={2} placeholder="Add a comment for the team..." value={comment} onChange={(e) => setComment(e.target.value)} />
              <button disabled={!comment.trim()} onClick={async () => { await send(`${base}/comments`, "post", { body: comment }); setComment(""); }}>Comment</button>
            </div>
          )}
        </div>
      ) : (
        <ol className="changelog">
          {[...t.events].reverse().map((e) => (
            <li key={e.id}><span className="muted">{formatDate(e.created_at)}</span> <strong>{e.actor_name}</strong>{" "}
              {e.field === "created" ? <>created the ticket: {e.new_value}</> : (
                <>changed <em>{FIELD_LABELS[e.field] ?? e.field}</em>{e.old_value && <> from <code>{e.old_value}</code></>}{e.new_value && <> to <code>{e.new_value}</code></>}</>
              )}</li>
          ))}
        </ol>
      )}
    </div>
  );
}
