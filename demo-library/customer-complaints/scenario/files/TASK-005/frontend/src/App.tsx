import { useEffect, useState } from "react";

import { api, getCurrentUserId, post, setCurrentUser } from "./api";
import { Badge, Banner, Empty, Modal, Notice, useLoad } from "./ui";

type User = { id: number; name: string; email: string; role: "agent" | "team" | "supervisor"; team: string | null };
type Config = { categories: string[]; severities: string[]; teams: string[]; team_for_category: Record<string, string> };
type Note = { id: number; author: string; status: string; text: string; created_at: string };
type Complaint = {
  id: number;
  reference: string;
  customer_name: string;
  contact: string;
  account_number: string;
  category: string;
  severity: "low" | "medium" | "high" | "critical";
  description: string;
  status: "open" | "in_progress" | "resolved" | "closed";
  team: string;
  logged_by: string;
  created_at: string;
  age_hours: number;
  notes?: Note[];
};
type Board = {
  total: number;
  buckets: { label: string; count: number }[];
  by_team: Record<string, number>;
  complaints: Complaint[];
};
type Tab = "complaints" | "log" | "supervisor";

const SEVERITY_TONE: Record<string, string> = { low: "neutral", medium: "info", high: "warn", critical: "bad" };
const STATUS_TONE: Record<string, string> = { open: "warn", in_progress: "info", resolved: "ok", closed: "neutral" };
const STATUS_LABEL: Record<string, string> = {
  open: "Open",
  in_progress: "In progress",
  resolved: "Resolved",
  closed: "Closed",
};

export function age(hours: number): string {
  if (hours < 1) return "under 1 h";
  if (hours < 48) return `${Math.round(hours)} h`;
  return `${Math.floor(hours / 24)} days`;
}

function when(value: string): string {
  return new Date(value.endsWith("Z") ? value : `${value}Z`).toLocaleString(undefined, {
    day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
  });
}

export default function App() {
  const users = useLoad(() => api<User[]>("/users"), []);
  const config = useLoad(() => api<Config>("/config"), []);
  const [userId, setUserId] = useState<number | null>(getCurrentUserId());
  const [tab, setTab] = useState<Tab>("complaints");
  const [notice, setNotice] = useState<Notice>(null);
  const [version, setVersion] = useState(0);

  const user = users.data?.find((u) => u.id === userId) ?? null;
  useEffect(() => {
    if (users.data && !user) {
      setCurrentUser(users.data[0].id);
      setUserId(users.data[0].id);
    }
  }, [users.data, user]);
  useEffect(() => {
    if (user?.role !== "agent" && tab === "log") setTab("complaints");
    if (user?.role !== "supervisor" && tab === "supervisor") setTab("complaints");
  }, [user, tab]);

  function switchUser(id: number) {
    setCurrentUser(id);
    setUserId(id);
    setNotice(null);
    setTab("complaints");
  }

  return (
    <>
      <div className="topbar">
        <div className="topbar-inner">
          <div className="brand"><span className="brand-mark">☎</span> Complaint Desk</div>
          <nav className="tabs" aria-label="Sections">
            <button className={`tab ${tab === "complaints" ? "active" : ""}`} onClick={() => setTab("complaints")}>
              {user?.role === "team" ? `${user.team} queue` : "Complaints"}
            </button>
            {user?.role === "agent" && (
              <button className={`tab ${tab === "log" ? "active" : ""}`} onClick={() => setTab("log")}>Log a complaint</button>
            )}
            {user?.role === "supervisor" && (
              <button className={`tab ${tab === "supervisor" ? "active" : ""}`} onClick={() => setTab("supervisor")}>
                Open by age
              </button>
            )}
          </nav>
          <label className="who">
            Signed in as
            <select value={userId ?? ""} onChange={(e) => switchUser(Number(e.target.value))} aria-label="Signed in as">
              {users.data?.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name} ({u.role === "team" ? `${u.team} team` : u.role})
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>
      <main>
        <Banner notice={notice} onClose={() => setNotice(null)} />
        {user && config.data && tab === "complaints" && (
          <ComplaintList key={user.id} user={user} config={config.data} version={version} onNotice={setNotice}
            onChange={() => setVersion((v) => v + 1)} />
        )}
        {user && config.data && tab === "log" && (
          <LogComplaint config={config.data} onLogged={(c) => {
            setNotice({ kind: "ok", text: `${c.reference} logged and assigned to the ${c.team} team.` });
            setVersion((v) => v + 1);
            setTab("complaints");
          }} />
        )}
        {user && tab === "supervisor" && <Supervisor version={version} onOpen={() => setTab("complaints")} />}
      </main>
    </>
  );
}

function LogComplaint({ config, onLogged }: { config: Config; onLogged: (c: Complaint) => void }) {
  const blank = { customer_name: "", contact: "", account_number: "", category: config.categories[0],
    severity: "medium", description: "" };
  const [form, setForm] = useState(blank);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: string, value: string) => setForm((f) => ({ ...f, [key]: value }));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onLogged(await post<Complaint>("/complaints", form));
      setForm(blank);
    } catch (exc) {
      setError((exc as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="page-head"><div><h1>Log a complaint</h1><p>It is routed to the right resolution team automatically.</p></div></div>
      <form className="card form" style={{ maxWidth: 680 }} onSubmit={submit}>
        {error && <Banner notice={{ kind: "error", text: error }} onClose={() => setError(null)} />}
        <div className="two">
          <label>Customer name<input required value={form.customer_name} onChange={(e) => set("customer_name", e.target.value)} /></label>
          <label>Contact (email or phone)<input required value={form.contact} onChange={(e) => set("contact", e.target.value)} /></label>
        </div>
        <div className="two">
          <label>Account number<input value={form.account_number} onChange={(e) => set("account_number", e.target.value)} /></label>
          <label>Category
            <select value={form.category} onChange={(e) => set("category", e.target.value)}>
              {config.categories.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
        </div>
        <label>Severity
          <select value={form.severity} onChange={(e) => set("severity", e.target.value)}>
            {config.severities.map((s) => <option key={s} value={s}>{s[0].toUpperCase() + s.slice(1)}</option>)}
          </select>
        </label>
        <label>What happened?
          <textarea required minLength={10} value={form.description} onChange={(e) => set("description", e.target.value)} />
        </label>
        <div className="row">
          <span className="muted">Will be assigned to: <strong>{config.team_for_category[form.category]}</strong> team</span>
          <button className="btn primary" disabled={busy}>Log complaint</button>
        </div>
      </form>
    </>
  );
}

function ComplaintList(props: {
  user: User; config: Config; version: number; onNotice: (n: Notice) => void; onChange: () => void;
}) {
  const [status, setStatus] = useState("active");
  const [category, setCategory] = useState("");
  const [severity, setSeverity] = useState("");
  const [q, setQ] = useState("");
  const [openId, setOpenId] = useState<number | null>(null);
  const list = useLoad(
    () => api<Complaint[]>(`/complaints?status=${status}&category=${encodeURIComponent(category)}&severity=${severity}&q=${encodeURIComponent(q)}`),
    [status, category, severity, q, props.version, props.user.id],
  );

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{props.user.role === "team" ? `${props.user.team} team queue` : "All complaints"}</h1>
          <p>{props.user.role === "agent" ? "Track what you have logged." : "Update status as you work through each one."}</p>
        </div>
        <div className="toolbar">
          <input placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search complaints" />
          <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
            <option value="active">Open and in progress</option>
            <option value="">All statuses</option>
            <option value="resolved">Resolved</option>
            <option value="closed">Closed</option>
          </select>
          {props.user.role !== "team" && (
            <select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Category">
              <option value="">All categories</option>
              {props.config.categories.map((c) => <option key={c}>{c}</option>)}
            </select>
          )}
          <select value={severity} onChange={(e) => setSeverity(e.target.value)} aria-label="Severity">
            <option value="">Any severity</option>
            {props.config.severities.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
      </div>
      {list.error && <Banner notice={{ kind: "error", text: list.error }} onClose={list.reload} />}
      {list.data && list.data.length === 0 && <Empty>No complaints match these filters.</Empty>}
      {list.data && list.data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Ref</th><th>Customer</th><th>Category</th><th>Severity</th><th>Status</th><th>Age</th></tr></thead>
            <tbody>
              {list.data.map((c) => (
                <tr key={c.id} onClick={() => setOpenId(c.id)} style={{ cursor: "pointer" }} tabIndex={0}
                  onKeyDown={(e) => e.key === "Enter" && setOpenId(c.id)}>
                  <td><strong>{c.reference}</strong></td>
                  <td>{c.customer_name}<div className="muted">{c.description.slice(0, 70)}{c.description.length > 70 ? "…" : ""}</div></td>
                  <td>{c.category}<div className="muted">{c.team} team</div></td>
                  <td><Badge tone={SEVERITY_TONE[c.severity]}>{c.severity}</Badge></td>
                  <td><Badge tone={STATUS_TONE[c.status]}>{STATUS_LABEL[c.status]}</Badge></td>
                  <td>{age(c.age_hours)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {openId !== null && (
        <Detail id={openId} user={props.user} onClose={() => setOpenId(null)}
          onSaved={(text) => { props.onNotice({ kind: "ok", text }); props.onChange(); list.reload(); }} />
      )}
    </>
  );
}

function Detail(props: { id: number; user: User; onClose: () => void; onSaved: (text: string) => void }) {
  const item = useLoad(() => api<Complaint>(`/complaints/${props.id}`), [props.id]);
  const [status, setStatus] = useState("in_progress");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const c = item.data;
  const canUpdate = props.user.role !== "agent" && c && c.status !== "closed";
  const options = !c ? [] : c.status === "resolved"
    ? [["in_progress", "Reopen (in progress)"], ...(props.user.role === "supervisor" ? [["closed", "Close"]] : [])]
    : [["in_progress", "In progress"], ["resolved", "Resolved"]];

  useEffect(() => {
    if (options.length) setStatus(options[0][0]);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [c?.status]);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const updated = await post<Complaint>(`/complaints/${props.id}/updates`, { status, note });
      setNote("");
      props.onSaved(`${updated.reference} is now ${STATUS_LABEL[updated.status].toLowerCase()}.`);
      item.reload();
    } catch (exc) {
      setError((exc as Error).message);
    }
  }

  return (
    <Modal title={c ? `${c.reference} · ${c.customer_name}` : "Complaint"} onClose={props.onClose}>
      {c && (
        <div className="stack">
          <div className="row">
            <span><Badge tone={SEVERITY_TONE[c.severity]}>{c.severity}</Badge> <Badge tone={STATUS_TONE[c.status]}>{STATUS_LABEL[c.status]}</Badge></span>
            <span className="muted">{c.category} · {c.team} team</span>
          </div>
          <p style={{ margin: 0 }}>{c.description}</p>
          <div className="muted">{c.contact}{c.account_number && ` · ${c.account_number}`} · logged by {c.logged_by} · {age(c.age_hours)} ago</div>
          <h3>History</h3>
          {c.notes && c.notes.length === 0 && <div className="muted">No updates yet.</div>}
          {c.notes?.map((n) => (
            <div className="card" key={n.id} style={{ padding: "10px 14px" }}>
              <div className="row"><strong>{n.author}</strong><span className="muted">{when(n.created_at)}</span></div>
              <Badge tone={STATUS_TONE[n.status]}>{STATUS_LABEL[n.status]}</Badge> <span>{n.text}</span>
            </div>
          ))}
          {canUpdate && (
            <form className="form" onSubmit={save}>
              {error && <Banner notice={{ kind: "error", text: error }} onClose={() => setError(null)} />}
              <label>New status
                <select value={status} onChange={(e) => setStatus(e.target.value)}>
                  {options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
              </label>
              <label>Note
                <textarea required minLength={3} value={note} onChange={(e) => setNote(e.target.value)}
                  placeholder="What was done or found?" />
              </label>
              <div className="actions"><button className="btn primary">Save update</button></div>
            </form>
          )}
        </div>
      )}
    </Modal>
  );
}

function Supervisor({ version, onOpen }: { version: number; onOpen: () => void }) {
  const board = useLoad(() => api<Board>("/supervisor/open"), [version]);
  const d = board.data;
  if (board.error) return <Banner notice={{ kind: "error", text: board.error }} onClose={board.reload} />;
  if (!d) return null;
  return (
    <>
      <div className="page-head">
        <div><h1>Open complaints by age</h1><p>Oldest first, so nothing is left waiting.</p></div>
        <button className="btn" onClick={onOpen}>Open the full list</button>
      </div>
      <div className="stats">
        <div className="stat"><b>{d.total}</b><span>Open complaints</span></div>
        {d.buckets.map((b, i) => (
          <div key={b.label} className={`stat ${i === 3 && b.count ? "bad" : i === 2 && b.count ? "warn" : ""}`}>
            <b>{b.count}</b><span>{b.label}</span>
          </div>
        ))}
      </div>
      <div className="row" style={{ justifyContent: "flex-start", marginBottom: 14 }}>
        {Object.entries(d.by_team).map(([team, count]) => <Badge key={team} tone="info">{team}: {count}</Badge>)}
      </div>
      {d.complaints.length === 0 ? <Empty>No open complaints.</Empty> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Age</th><th>Ref</th><th>Customer</th><th>Team</th><th>Severity</th><th>Status</th></tr></thead>
            <tbody>
              {d.complaints.map((c) => (
                <tr key={c.id}>
                  <td><strong>{age(c.age_hours)}</strong></td>
                  <td>{c.reference}</td>
                  <td>{c.customer_name}<div className="muted">{c.category}</div></td>
                  <td>{c.team}</td>
                  <td><Badge tone={SEVERITY_TONE[c.severity]}>{c.severity}</Badge></td>
                  <td><Badge tone={STATUS_TONE[c.status]}>{STATUS_LABEL[c.status]}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
