import { useEffect, useState } from "react";

import { api, getCurrentUserId, post, setCurrentUser } from "./api";
import { Badge, Banner, Empty, Modal, Notice, fmtDate, today, useLoad } from "./ui";

type User = { id: number; name: string; email: string; role: "staff" | "manager" };
type Equipment = {
  id: number;
  name: string;
  category: string;
  asset_tag: string;
  description: string;
  status: "available" | "on_loan" | "overdue";
  on_loan_until: string | null;
  booked_until: string | null;
};
type Loan = {
  id: number;
  equipment: { id: number; name: string; asset_tag: string; category: string };
  borrower: { id: number; name: string; email: string };
  start_date: string;
  end_date: string;
  purpose: string;
  status: "pending" | "approved" | "rejected" | "returned";
  decision_note: string;
  decided_by: string | null;
  returned_on: string | null;
  overdue: boolean;
  days_overdue: number;
};
type Dashboard = {
  overdue: Loan[];
  due_soon: Loan[];
  counts: { overdue: number; on_loan: number; due_soon: number; pending: number };
};

type Tab = "equipment" | "mine" | "approvals" | "overdue";

const STATUS_TONE: Record<string, string> = {
  pending: "warn",
  approved: "ok",
  rejected: "bad",
  returned: "neutral",
  available: "ok",
  on_loan: "warn",
  overdue: "bad",
};
const STATUS_LABEL: Record<string, string> = {
  available: "Available",
  on_loan: "On loan",
  overdue: "Overdue",
  pending: "Pending approval",
  approved: "Approved",
  rejected: "Rejected",
  returned: "Returned",
};

export default function App() {
  const users = useLoad(() => api<User[]>("/users"), []);
  const [userId, setUserId] = useState<number | null>(getCurrentUserId());
  const [tab, setTab] = useState<Tab>("equipment");
  const [notice, setNotice] = useState<Notice>(null);

  const user = users.data?.find((u) => u.id === userId) ?? null;
  useEffect(() => {
    if (users.data && !user) {
      const first = users.data.find((u) => u.role === "staff") ?? users.data[0];
      setCurrentUser(first.id);
      setUserId(first.id);
    }
  }, [users.data, user]);

  const isManager = user?.role === "manager";
  const dash = useLoad(() => (isManager ? api<Dashboard>("/dashboard") : Promise.resolve(null)), [userId, isManager, tab]);

  useEffect(() => {
    if (!isManager && (tab === "approvals" || tab === "overdue")) setTab("equipment");
  }, [isManager, tab]);

  function switchUser(id: number) {
    setCurrentUser(id);
    setUserId(id);
    setNotice(null);
  }

  return (
    <>
      <div className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <span className="brand-mark">⚙</span> Equipment Loans
          </div>
          <nav className="tabs" aria-label="Sections">
            <TabButton id="equipment" tab={tab} setTab={setTab}>Equipment</TabButton>
            <TabButton id="mine" tab={tab} setTab={setTab}>My loans</TabButton>
            {isManager && (
              <>
                <TabButton id="approvals" tab={tab} setTab={setTab} count={dash.data?.counts.pending}>
                  Approvals
                </TabButton>
                <TabButton id="overdue" tab={tab} setTab={setTab} count={dash.data?.counts.overdue}>
                  Overdue
                </TabButton>
              </>
            )}
          </nav>
          <label className="who">
            Signed in as
            <select value={userId ?? ""} onChange={(e) => switchUser(Number(e.target.value))} aria-label="Signed in as">
              {users.data?.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name} ({u.role})
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>
      <main>
        <Banner notice={notice} onClose={() => setNotice(null)} />
        {users.error && <Banner notice={{ kind: "error", text: users.error }} onClose={users.reload} />}
        {user && tab === "equipment" && <EquipmentPage onNotice={setNotice} />}
        {user && tab === "mine" && <MyLoans onNotice={setNotice} />}
        {user && isManager && tab === "approvals" && <Approvals onNotice={setNotice} onChange={dash.reload} />}
        {user && isManager && tab === "overdue" && <Overdue data={dash.data} onNotice={setNotice} onChange={dash.reload} />}
      </main>
    </>
  );
}

function TabButton(props: { id: Tab; tab: Tab; setTab: (t: Tab) => void; count?: number; children: string }) {
  return (
    <button className={`tab ${props.tab === props.id ? "active" : ""}`} onClick={() => props.setTab(props.id)}
      aria-current={props.tab === props.id ? "page" : undefined}>
      {props.children}
      {!!props.count && <span className="count">{props.count}</span>}
    </button>
  );
}

function EquipmentPage({ onNotice }: { onNotice: (n: Notice) => void }) {
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [availableOnly, setAvailableOnly] = useState(false);
  const [target, setTarget] = useState<Equipment | null>(null);
  const categories = useLoad(() => api<string[]>("/equipment/categories"), []);
  const items = useLoad(
    () => api<Equipment[]>(`/equipment?q=${encodeURIComponent(q)}&category=${encodeURIComponent(category)}`),
    [q, category],
  );
  const shown = (items.data ?? []).filter((i) => !availableOnly || i.status === "available");

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Equipment catalogue</h1>
          <p>Find what you need and request it for the dates you want.</p>
        </div>
        <div className="toolbar">
          <input placeholder="Search equipment" value={q} onChange={(e) => setQ(e.target.value)}
            aria-label="Search equipment" />
          <select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Category">
            <option value="">All categories</option>
            {categories.data?.map((c) => <option key={c}>{c}</option>)}
          </select>
          <label style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
            <input type="checkbox" checked={availableOnly} onChange={(e) => setAvailableOnly(e.target.checked)} />
            Available now
          </label>
        </div>
      </div>
      {items.error && <Banner notice={{ kind: "error", text: items.error }} onClose={items.reload} />}
      {!items.loading && shown.length === 0 && <Empty>No equipment matches your search.</Empty>}
      <div className="grid">
        {shown.map((item) => (
          <article className="card stack" key={item.id}>
            <div className="row">
              <strong>{item.name}</strong>
              <Badge tone={STATUS_TONE[item.status]}>{STATUS_LABEL[item.status]}</Badge>
            </div>
            <div className="muted">{item.category} · {item.asset_tag}</div>
            <div>{item.description}</div>
            {item.status !== "available" && <div className="muted">Due back {fmtDate(item.on_loan_until)}</div>}
            <div className="actions">
              <button className="btn primary" onClick={() => setTarget(item)}>Request loan</button>
            </div>
          </article>
        ))}
      </div>
      {target && (
        <RequestModal item={target} onClose={() => setTarget(null)}
          onDone={() => {
            setTarget(null);
            items.reload();
            onNotice({ kind: "ok", text: `Request sent for ${target.name}. A manager will review it.` });
          }} />
      )}
    </>
  );
}

function RequestModal({ item, onClose, onDone }: { item: Equipment; onClose: () => void; onDone: () => void }) {
  const [start, setStart] = useState(today(1));
  const [end, setEnd] = useState(today(5));
  const [purpose, setPurpose] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await post("/loans", { equipment_id: item.id, start_date: start, end_date: end, purpose });
      onDone();
    } catch (exc) {
      setError((exc as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title={`Request ${item.name}`} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        {error && <Banner notice={{ kind: "error", text: error }} onClose={() => setError(null)} />}
        <div className="two">
          <label>Start date
            <input type="date" required min={today()} value={start} onChange={(e) => setStart(e.target.value)} />
          </label>
          <label>Return date
            <input type="date" required min={start} value={end} onChange={(e) => setEnd(e.target.value)} />
          </label>
        </div>
        <label>What is it for?
          <textarea required minLength={3} value={purpose} onChange={(e) => setPurpose(e.target.value)}
            placeholder="e.g. Commissioning test of the pump controller" />
        </label>
        <div className="actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button className="btn primary" disabled={busy}>Send request</button>
        </div>
      </form>
    </Modal>
  );
}

function LoanTable({ loans, actions }: { loans: Loan[]; actions?: (loan: Loan) => React.ReactNode }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Equipment</th><th>Borrower</th><th>Dates</th><th>Status</th>{actions && <th />}
          </tr>
        </thead>
        <tbody>
          {loans.map((loan) => (
            <tr key={loan.id}>
              <td>
                <strong>{loan.equipment.name}</strong>
                <div className="muted">{loan.equipment.asset_tag} · {loan.purpose}</div>
              </td>
              <td>{loan.borrower.name}<div className="muted">{loan.borrower.email}</div></td>
              <td>{fmtDate(loan.start_date)} → {fmtDate(loan.end_date)}
                {loan.returned_on && <div className="muted">Returned {fmtDate(loan.returned_on)}</div>}
              </td>
              <td>
                {loan.overdue
                  ? <Badge tone="bad">{loan.days_overdue} day{loan.days_overdue === 1 ? "" : "s"} overdue</Badge>
                  : <Badge tone={STATUS_TONE[loan.status]}>{STATUS_LABEL[loan.status]}</Badge>}
                {loan.decision_note && <div className="muted">“{loan.decision_note}”</div>}
              </td>
              {actions && <td>{actions(loan)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function MyLoans({ onNotice }: { onNotice: (n: Notice) => void }) {
  const loans = useLoad(() => api<Loan[]>("/loans?scope=mine"), []);
  return (
    <>
      <div className="page-head"><div><h1>My loans</h1><p>Your requests and what is currently with you.</p></div></div>
      {loans.error && <Banner notice={{ kind: "error", text: loans.error }} onClose={() => onNotice(null)} />}
      {loans.data && loans.data.length === 0 && <Empty>You have not requested any equipment yet.</Empty>}
      {loans.data && loans.data.length > 0 && <LoanTable loans={loans.data} />}
    </>
  );
}

function Approvals({ onNotice, onChange }: { onNotice: (n: Notice) => void; onChange: () => void }) {
  const pending = useLoad(() => api<Loan[]>("/loans?scope=all&status=pending"), []);
  const [rejecting, setRejecting] = useState<Loan | null>(null);
  const [reason, setReason] = useState("");

  async function decide(loan: Loan, approve: boolean, note = "") {
    try {
      await post(`/loans/${loan.id}/decision`, { approve, note });
      onNotice({ kind: "ok", text: `${approve ? "Approved" : "Rejected"} ${loan.equipment.name} for ${loan.borrower.name}.` });
      setRejecting(null);
      setReason("");
    } catch (exc) {
      onNotice({ kind: "error", text: (exc as Error).message });
    }
    pending.reload();
    onChange();
  }

  return (
    <>
      <div className="page-head"><div><h1>Approvals</h1><p>Requests waiting for your decision.</p></div></div>
      {pending.data && pending.data.length === 0 && <Empty>Nothing waiting. You are all caught up.</Empty>}
      {pending.data && pending.data.length > 0 && (
        <LoanTable loans={pending.data} actions={(loan) => (
          <div className="actions" style={{ marginTop: 0 }}>
            <button className="btn primary" onClick={() => decide(loan, true)}>Approve</button>
            <button className="btn danger" onClick={() => setRejecting(loan)}>Reject</button>
          </div>
        )} />
      )}
      {rejecting && (
        <Modal title="Reject request" onClose={() => setRejecting(null)}>
          <form className="form" onSubmit={(e) => { e.preventDefault(); decide(rejecting, false, reason); }}>
            <p>{rejecting.borrower.name} asked for <strong>{rejecting.equipment.name}</strong>.</p>
            <label>Reason (shared with the requester)
              <textarea required value={reason} onChange={(e) => setReason(e.target.value)} />
            </label>
            <div className="actions">
              <button type="button" className="btn" onClick={() => setRejecting(null)}>Cancel</button>
              <button className="btn primary">Reject request</button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}

function Overdue(props: { data: Dashboard | null; onNotice: (n: Notice) => void; onChange: () => void }) {
  const { data } = props;
  async function markReturned(loan: Loan) {
    try {
      await post(`/loans/${loan.id}/return`);
      props.onNotice({ kind: "ok", text: `${loan.equipment.name} marked as returned.` });
    } catch (exc) {
      props.onNotice({ kind: "error", text: (exc as Error).message });
    }
    props.onChange();
  }
  if (!data) return null;
  return (
    <>
      <div className="page-head"><div><h1>Overdue dashboard</h1><p>Equipment that should already be back.</p></div></div>
      <div className="stats">
        <div className="stat bad"><b>{data.counts.overdue}</b><span>Overdue</span></div>
        <div className="stat warn"><b>{data.counts.due_soon}</b><span>Due in 3 days</span></div>
        <div className="stat"><b>{data.counts.on_loan}</b><span>Currently on loan</span></div>
        <div className="stat"><b>{data.counts.pending}</b><span>Awaiting approval</span></div>
      </div>
      <h2 style={{ marginBottom: 10 }}>Overdue now</h2>
      {data.overdue.length === 0 ? <Empty>Nothing is overdue. 🎉</Empty> : (
        <LoanTable loans={data.overdue} actions={(loan) => (
          <button className="btn" onClick={() => markReturned(loan)}>Mark returned</button>
        )} />
      )}
      {data.due_soon.length > 0 && (
        <>
          <h2 style={{ margin: "22px 0 10px" }}>Due in the next 3 days</h2>
          <LoanTable loans={data.due_soon} actions={(loan) => (
            <button className="btn" onClick={() => markReturned(loan)}>Mark returned</button>
          )} />
        </>
      )}
    </>
  );
}
