"use client";

import Link from "next/link";
import { useState } from "react";

import { api } from "@/lib/api";
import { COLUMNS } from "@/lib/ticketing";
import type { Agent, Member } from "@/lib/types";

import { Avatar } from "./Avatar";
import { ErrorBox } from "./Common";
import { useProject } from "./ProjectContext";

export const CAPABILITY_LABEL: Record<string, string> = {
  delivery: "Delivery", analysis: "Analysis", architecture: "Architecture", engineering: "Engineering",
  testing: "Testing", documentation: "Documentation", specialist: "Specialist review",
};
export const EMAIL_DOMAINS = ["ey.com", "gds.ey.com"];
export const ROLES = ["product_owner", "architect", "technical_lead", "engineer", "qa", "release_owner", "contributor", "viewer"];
const EDIT_ROLES = ["product_owner", "contributor", "technical_lead", "engineer", "architect", "qa", "release_owner"];

export function useCanEdit() {
  const { project } = useProject();
  return Boolean(project?.my_roles.some((r) => EDIT_ROLES.includes(r)));
}

/** "Who is on this project": every persona the Delivery Lead built for the use case, with what each one does. */
export function PersonaSummary() {
  const { project, agents, now } = useProject();
  if (!project) return null;
  const active = new Set(now?.active_agent_keys ?? []);
  if (!agents.length) {
    return (
      <div className="persona-summary empty">
        <strong>Personas:</strong> the Delivery Lead designs the AI team from your use case when the build starts. The roles,
        and how many people are needed, depend on what you describe.
      </div>
    );
  }
  return (
    <div className="persona-summary">
      <div className="persona-summary-head">
        <strong>{agents.length} AI personas built for this use case</strong>
        <span className="muted small"> - {active.size ? `${active.size} working now` : "nobody is working right now"}</span>
      </div>
      <ul className="persona-list">
        {agents.map((a) => (
          <li key={a.id} className={active.has(a.key) ? "working" : ""}>
            <Avatar name={a.name} agentKey={a.key} size={30} active={active.has(a.key)} />
            <div>
              <div className="persona-name">{a.name}{active.has(a.key) && <span className="live-dot" title="Working now" />}</div>
              <div className="muted small">{a.role}</div>
              <div className="persona-resp small">{a.responsibilities[0]}{a.responsibilities.length > 1 ? ` +${a.responsibilities.length - 1} more` : ""}</div>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** One AI team member. Edit mode changes the display name, role title and work email. */
export function AgentCard({ agent }: { agent: Agent }) {
  const { project, now, reloadTeam } = useProject();
  const canEdit = useCanEdit();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ name: agent.name, role: agent.role, email: agent.email });
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  if (!project) return null;
  const doing = now?.working.filter((w) => w.agent?.key === agent.key) ?? [];
  const total = Object.values(agent.workload).reduce((x, y) => x + y, 0);

  async function save() {
    setSaving(true);
    setError(null);
    try {
      await api.patch(`/api/projects/${project!.id}/team/${agent.key}`, form);
      setEditing(false);
      await reloadTeam();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <article className={`agent-card ${doing.length ? "agent-working" : ""}`}>
      <header>
        <Avatar name={agent.name} agentKey={agent.key} size={46} active={doing.length > 0} />
        <div className="agent-id">
          {editing ? (
            <div className="edit-fields">
              <label>Name<input value={form.name} maxLength={60} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
              <label>Role<input value={form.role} maxLength={80} onChange={(e) => setForm({ ...form, role: e.target.value })} /></label>
              <label>Work email
                <input value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="name@ey.com" />
              </label>
              <span className="muted small">Allowed domains: @{EMAIL_DOMAINS.join(", @")}</span>
            </div>
          ) : (
            <>
              <h3>{agent.name}</h3>
              <div className="muted">{agent.role}</div>
              <div className="email small">{agent.email}</div>
            </>
          )}
          <span className="kind-badge kind-ai">AI agent</span>{" "}
          <span className={`cap cap-${agent.capability}`}>{CAPABILITY_LABEL[agent.capability] ?? agent.capability}</span>
          <span className="muted small"> {agent.key}</span>
        </div>
      </header>
      {doing.length > 0 && (
        <p className="now-working">
          <span className="live-dot" /> Working on{" "}
          {doing.map((d) => (
            <Link key={d.ticket_key} href={`/projects/${project.id}/tickets/${d.ticket_key}`}><strong>{d.ticket_key}</strong> {d.ticket_title}</Link>
          ))}
        </p>
      )}
      <ErrorBox error={error} />
      {canEdit && (
        <p className="card-actions">
          {editing ? (
            <>
              <button disabled={saving || form.name.trim().length < 2} onClick={() => void save()}>Save</button>{" "}
              <button className="secondary" onClick={() => { setEditing(false); setForm({ name: agent.name, role: agent.role, email: agent.email }); setError(null); }}>Cancel</button>
            </>
          ) : <button className="secondary small-btn" onClick={() => setEditing(true)}>Edit name and details</button>}
        </p>
      )}
      <p className="persona">{agent.persona}</p>
      <h4>Responsibilities</h4>
      <ul>{agent.responsibilities.map((r) => <li key={r}>{r}</li>)}</ul>
      {agent.skills.length > 0 && <p>{agent.skills.map((s) => <span className="chip-static" key={s}>{s}</span>)}</p>}
      <h4>Tickets ({total})</h4>
      <div className="workload" title={COLUMNS.map((c) => `${c.label}: ${agent.workload[c.status] ?? 0}`).join(" · ")}>
        {COLUMNS.map((c) => (agent.workload[c.status] ? <span key={c.status} className={`wl wl-${c.status.toLowerCase()}`} style={{ flex: agent.workload[c.status] }}>{agent.workload[c.status]}</span> : null))}
      </div>
      <Link href={`/projects/${project.id}/board?agent=${agent.key}`}>View their tickets →</Link>
    </article>
  );
}

/** Everyone on the project in one table: the AI personas who do the work and the people who approve it. */
export function PeopleTable({ allowAdd = true }: { allowAdd?: boolean }) {
  const { project, members, agents, now, reloadTeam } = useProject();
  const canEdit = useCanEdit();
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [form, setForm] = useState({ name: "", role: "", email: "" });
  const [newEmail, setNewEmail] = useState("");
  const [newRole, setNewRole] = useState("architect");
  if (!project) return null;
  const owner = project.my_roles.includes("product_owner");
  const active = new Set(now?.active_agent_keys ?? []);

  const guard = async (fn: () => Promise<unknown>) => {
    try {
      setError(null);
      await fn();
      await reloadTeam();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };
  const edit = (id: string, name: string, role: string, email: string) => {
    setEditing(id);
    setForm({ name, role, email });
    setError(null);
  };
  const cancel = <button className="secondary small-btn" onClick={() => setEditing(null)}>Cancel</button>;
  const field = (key: "name" | "role" | "email", label: string, max: number) => (
    <input value={form[key]} maxLength={max} aria-label={label} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
  );

  const byPerson = new Map<string, { member: Member; roles: Member[] }>();
  for (const m of members) {
    const entry = byPerson.get(m.user.id);
    if (entry) entry.roles.push(m);
    else byPerson.set(m.user.id, { member: m, roles: [m] });
  }

  return (
    <>
      <ErrorBox error={error} />
      <table className="people">
        <thead><tr><th>Name</th><th>Work email</th><th>Role on this project</th><th /></tr></thead>
        <tbody>
          {agents.map((agent) => {
            const open = editing === `agent:${agent.key}`;
            return (
              <tr key={agent.key}>
                <td>
                  <span className="person-cell">
                    <Avatar name={agent.name} agentKey={agent.key} size={28} active={active.has(agent.key)} />
                    {open ? field("name", "Name", 80) : <strong>{agent.name}</strong>}
                    <span className="kind-badge kind-ai">AI agent</span>
                  </span>
                </td>
                <td className="email">{open ? field("email", "Work email", 120) : agent.email}</td>
                <td>{open ? field("role", "Role title", 80) : agent.role}</td>
                <td>{canEdit && (open ? (
                  <>
                    <button className="small-btn" disabled={form.name.trim().length < 2}
                      onClick={() => void guard(async () => { await api.patch(`/api/projects/${project.id}/team/${agent.key}`, form); setEditing(null); })}>Save</button>{" "}
                    {cancel}
                  </>
                ) : <button className="secondary small-btn" onClick={() => edit(`agent:${agent.key}`, agent.name, agent.role, agent.email)}>Edit</button>)}</td>
              </tr>
            );
          })}
          {[...byPerson.values()].map(({ member, roles }) => {
            const open = editing === `member:${member.id}`;
            return (
              <tr key={member.user.id}>
                <td>
                  <span className="person-cell">
                    <Avatar name={member.user.display_name} agentKey={member.user.id.slice(0, 2)} size={28} kind="person" />
                    {open ? field("name", "Name", 80) : <strong>{member.user.display_name}</strong>}
                    <span className="kind-badge kind-human">Person</span>
                  </span>
                </td>
                <td className="email">{open ? field("email", "Work email", 120) : member.user.email}</td>
                <td>{roles.map((r) => (
                  <span className="chip-static" key={r.id}>{r.role.replaceAll("_", " ")}
                    {owner && <button className="link x" title="Remove this role" onClick={() => void guard(() => api.del(`/api/projects/${project.id}/members/${r.id}`))}>×</button>}
                  </span>
                ))}</td>
                <td>{owner && (open ? (
                  <>
                    <button className="small-btn" disabled={form.name.trim().length < 2}
                      onClick={() => void guard(async () => { await api.patch(`/api/projects/${project.id}/members/${member.id}`, { display_name: form.name, email: form.email }); setEditing(null); })}>Save</button>{" "}
                    {cancel}
                  </>
                ) : <button className="secondary small-btn" onClick={() => edit(`member:${member.id}`, member.user.display_name, "", member.user.email)}>Edit</button>)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {allowAdd && owner && (
        <form className="inline-form" onSubmit={(e) => { e.preventDefault(); void guard(async () => { await api.post(`/api/projects/${project.id}/members`, { email: newEmail, role: newRole }); setNewEmail(""); }); }}>
          <input placeholder="Add a person: name@ey.com or name@gds.ey.com" value={newEmail} onChange={(e) => setNewEmail(e.target.value)} required />
          <select value={newRole} onChange={(e) => setNewRole(e.target.value)}>{ROLES.map((r) => <option key={r} value={r}>{r.replaceAll("_", " ")}</option>)}</select>
          <button type="submit">Add person</button>
        </form>
      )}
    </>
  );
}
