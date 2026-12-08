import { ReactElement, useEffect, useState } from "react";

import { api, getCurrentUserId, post, setCurrentUser } from "./api";
import { Badge, Banner, Empty, Modal, Notice, fmtDate, today, useLoad } from "./ui";

type User = { id: number; name: string; email: string; role: "employee" | "admin" };
type Booking = {
  id: number;
  room: { id: number; name: string; capacity: number };
  booked_by: { id: number; name: string };
  day: string;
  start: string;
  end: string;
  purpose: string;
  status: "confirmed" | "cancelled";
};
type Room = { id: number; name: string; capacity: number; floor: string; amenities: string; active: boolean };
type RoomDay = Room & { bookings: Booking[]; free_slots: string[] };
type Day = { day: string; opens: string; closes: string; step_minutes: number; rooms: RoomDay[] };
type Tab = "rooms" | "mine" | "admin";

function slotsBetween(opens: string, closes: string, step: number): string[] {
  const toMin = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));
  const out: string[] = [];
  for (let m = toMin(opens); m < toMin(closes); m += step) {
    out.push(`${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`);
  }
  return out;
}

const addMinutes = (time: string, minutes: number): string => {
  const total = Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5)) + minutes;
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
};

export default function App() {
  const users = useLoad(() => api<User[]>("/users"), []);
  const [userId, setUserId] = useState<number | null>(getCurrentUserId());
  const [tab, setTab] = useState<Tab>("rooms");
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
    if (user && user.role !== "admin" && tab === "admin") setTab("rooms");
  }, [user, tab]);

  return (
    <>
      <div className="topbar">
        <div className="topbar-inner">
          <div className="brand"><span className="brand-mark">▦</span> Room Booking</div>
          <nav className="tabs" aria-label="Sections">
            <button className={`tab ${tab === "rooms" ? "active" : ""}`} onClick={() => setTab("rooms")}>Book a room</button>
            <button className={`tab ${tab === "mine" ? "active" : ""}`} onClick={() => setTab("mine")}>My bookings</button>
            {user?.role === "admin" && (
              <button className={`tab ${tab === "admin" ? "active" : ""}`} onClick={() => setTab("admin")}>Manage rooms</button>
            )}
          </nav>
          <label className="who">
            Signed in as
            <select value={userId ?? ""} aria-label="Signed in as" onChange={(e) => {
              setCurrentUser(Number(e.target.value));
              setUserId(Number(e.target.value));
              setNotice(null);
            }}>
              {users.data?.map((u) => <option key={u.id} value={u.id}>{u.name} ({u.role})</option>)}
            </select>
          </label>
        </div>
      </div>
      <main>
        <Banner notice={notice} onClose={() => setNotice(null)} />
        {user && tab === "rooms" && <BookRoom user={user} version={version} onNotice={setNotice}
          onChange={() => setVersion((v) => v + 1)} />}
        {user && tab === "mine" && <MyBookings version={version} onNotice={setNotice}
          onChange={() => setVersion((v) => v + 1)} />}
        {user && tab === "admin" && <ManageRooms onNotice={setNotice} onChange={() => setVersion((v) => v + 1)} />}
      </main>
    </>
  );
}

function BookRoom(props: { user: User; version: number; onNotice: (n: Notice) => void; onChange: () => void }) {
  const [day, setDay] = useState(today());
  const [capacity, setCapacity] = useState(0);
  const [pick, setPick] = useState<{ room: RoomDay; start: string } | null>(null);
  const data = useLoad(() => api<Day>(`/availability?day=${day}&min_capacity=${capacity}`), [day, capacity, props.version]);
  const d = data.data;
  const slots = d ? slotsBetween(d.opens, d.closes, d.step_minutes) : [];

  return (
    <>
      <div className="page-head">
        <div><h1>Book a room</h1><p>Pick a day, then click a free slot.</p></div>
        <div className="toolbar">
          <button className="btn" onClick={() => setDay(today())}>Today</button>
          <input type="date" value={day} min={today()} onChange={(e) => e.target.value && setDay(e.target.value)} aria-label="Day" />
          <select value={capacity} onChange={(e) => setCapacity(Number(e.target.value))} aria-label="Minimum capacity">
            <option value={0}>Any size</option>
            <option value={6}>6+ people</option>
            <option value={10}>10+ people</option>
            <option value={20}>20+ people</option>
          </select>
        </div>
      </div>
      {data.error && <Banner notice={{ kind: "error", text: data.error }} onClose={data.reload} />}
      {d && d.rooms.length === 0 && <Empty>No rooms match that size.</Empty>}
      {d && d.rooms.length > 0 && (
        <>
          <div className="sched">
            <div className="sched-grid" style={{ gridTemplateColumns: `170px repeat(${slots.length}, minmax(44px, 1fr))` }}>
              <div className="sched-head">{fmtDate(d.day)}</div>
              {slots.map((s) => <div className="sched-head" key={s}>{s.endsWith(":00") ? s : ""}</div>)}
              {d.rooms.map((room) => (
                <RoomRow key={room.id} room={room} slots={slots} step={d.step_minutes} me={props.user.id}
                  day={d.day} onPick={(start) => setPick({ room, start })} />
              ))}
            </div>
          </div>
          <div className="legend">
            <span><i style={{ background: "var(--ok-soft)" }} />Free</span>
            <span><i style={{ background: "var(--brand)" }} />Booked</span>
            <span><i style={{ background: "#12805c" }} />Your booking</span>
          </div>
        </>
      )}
      {pick && d && (
        <BookModal room={pick.room} day={d.day} start={pick.start} closes={d.closes} step={d.step_minutes}
          onClose={() => setPick(null)}
          onDone={(b) => {
            setPick(null);
            props.onNotice({ kind: "ok", text: `${b.room.name} booked on ${fmtDate(b.day)}, ${b.start}–${b.end}.` });
            props.onChange();
          }} />
      )}
    </>
  );
}

function RoomRow(props: { room: RoomDay; slots: string[]; step: number; me: number; day: string; onPick: (start: string) => void }) {
  const { room } = props;
  const cells: ReactElement[] = [];
  const nowTime = new Date();
  const isToday = props.day === today();
  for (const slot of props.slots) {
    const booking = room.bookings.find((b) => b.start <= slot && slot < b.end);
    if (booking) {
      if (booking.start === slot) {
        const span = Math.max(1, Math.round(((Number(booking.end.slice(0, 2)) * 60 + Number(booking.end.slice(3))) -
          (Number(slot.slice(0, 2)) * 60 + Number(slot.slice(3)))) / props.step));
        cells.push(
          <div key={slot} className={`slot taken ${booking.booked_by.id === props.me ? "mine" : ""}`}
            style={{ gridColumn: `span ${span}`, display: "flex", alignItems: "center" }}
            title={`${booking.start}–${booking.end} · ${booking.purpose} · ${booking.booked_by.name}`}>
            {booking.purpose}
          </div>,
        );
      }
      continue;
    }
    const past = isToday && Number(slot.slice(0, 2)) * 60 + Number(slot.slice(3)) <= nowTime.getHours() * 60 + nowTime.getMinutes();
    cells.push(
      <button key={slot} className="slot" disabled={past} style={past ? { background: "#eceef4", cursor: "not-allowed" } : undefined}
        aria-label={`Book ${room.name} at ${slot}`} onClick={() => props.onPick(slot)} />,
    );
  }
  return (
    <>
      <div className="sched-room"><b>{room.name}</b><span className="muted">{room.capacity} people · {room.floor}</span></div>
      {cells}
    </>
  );
}

function BookModal(props: {
  room: RoomDay; day: string; start: string; closes: string; step: number; onClose: () => void; onDone: (b: Booking) => void;
}) {
  const [start, setStart] = useState(props.start);
  const [end, setEnd] = useState(addMinutes(props.start, 60) > props.closes ? props.closes : addMinutes(props.start, 60));
  const [purpose, setPurpose] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const all = slotsBetween("08:00", "18:30", props.step);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      props.onDone(await post<Booking>("/bookings", { room_id: props.room.id, day: props.day, start, end, purpose }));
    } catch (exc) {
      setError((exc as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title={`Book ${props.room.name}`} onClose={props.onClose}>
      <form className="form" onSubmit={submit}>
        {error && <Banner notice={{ kind: "error", text: error }} onClose={() => setError(null)} />}
        <div className="muted">{fmtDate(props.day)} · {props.room.capacity} people · {props.room.amenities || "no extras"}</div>
        <div className="two">
          <label>From<select value={start} onChange={(e) => setStart(e.target.value)}>
            {all.slice(0, -1).map((t) => <option key={t}>{t}</option>)}</select></label>
          <label>Until<select value={end} onChange={(e) => setEnd(e.target.value)}>
            {all.slice(1).map((t) => <option key={t}>{t}</option>)}</select></label>
        </div>
        <label>Purpose
          <input required minLength={3} value={purpose} onChange={(e) => setPurpose(e.target.value)} placeholder="e.g. Sprint planning" />
        </label>
        <div className="actions">
          <button type="button" className="btn" onClick={props.onClose}>Cancel</button>
          <button className="btn primary" disabled={busy}>Confirm booking</button>
        </div>
      </form>
    </Modal>
  );
}

function MyBookings(props: { version: number; onNotice: (n: Notice) => void; onChange: () => void }) {
  const list = useLoad(() => api<Booking[]>("/bookings"), [props.version]);

  async function cancel(b: Booking) {
    if (!window.confirm(`Cancel ${b.room.name} on ${fmtDate(b.day)} at ${b.start}?`)) return;
    try {
      await api(`/bookings/${b.id}`, { method: "DELETE" });
      props.onNotice({ kind: "ok", text: `Cancelled ${b.room.name} on ${fmtDate(b.day)}.` });
    } catch (exc) {
      props.onNotice({ kind: "error", text: (exc as Error).message });
    }
    props.onChange();
    list.reload();
  }

  return (
    <>
      <div className="page-head"><div><h1>My bookings</h1><p>Upcoming rooms you have reserved.</p></div></div>
      {list.data && list.data.length === 0 && <Empty>You have no upcoming bookings.</Empty>}
      {list.data && list.data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Room</th><th>When</th><th>Purpose</th><th>Status</th><th /></tr></thead>
            <tbody>
              {list.data.map((b) => (
                <tr key={b.id}>
                  <td><strong>{b.room.name}</strong><div className="muted">{b.room.capacity} people</div></td>
                  <td>{fmtDate(b.day)}<div className="muted">{b.start}–{b.end}</div></td>
                  <td>{b.purpose}</td>
                  <td><Badge tone={b.status === "confirmed" ? "ok" : "neutral"}>{b.status === "confirmed" ? "Confirmed" : "Cancelled"}</Badge></td>
                  <td>{b.status === "confirmed" && <button className="btn danger" onClick={() => cancel(b)}>Cancel</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function ManageRooms({ onNotice, onChange }: { onNotice: (n: Notice) => void; onChange: () => void }) {
  const rooms = useLoad(() => api<Room[]>("/rooms?include_inactive=true"), []);
  const [editing, setEditing] = useState<Room | "new" | null>(null);

  async function setActive(room: Room, active: boolean) {
    try {
      await post(`/rooms/${room.id}/active`, { active });
      onNotice({ kind: "ok", text: `${room.name} ${active ? "is available again" : "has been retired"}.` });
    } catch (exc) {
      const message = (exc as Error).message;
      if (message.includes("upcoming booking") && window.confirm(`${message}\n\nCancel those bookings and retire ${room.name}?`)) {
        await post(`/rooms/${room.id}/active`, { active, cancel_future_bookings: true });
        onNotice({ kind: "ok", text: `${room.name} retired and its upcoming bookings were cancelled.` });
      } else if (!message.includes("upcoming booking")) {
        onNotice({ kind: "error", text: message });
      }
    }
    rooms.reload();
    onChange();
  }

  return (
    <>
      <div className="page-head">
        <div><h1>Manage rooms</h1><p>Add rooms, change capacity, or retire a room.</p></div>
        <button className="btn primary" onClick={() => setEditing("new")}>Add room</button>
      </div>
      {rooms.data && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Room</th><th>Capacity</th><th>Amenities</th><th>Status</th><th /></tr></thead>
            <tbody>
              {rooms.data.map((r) => (
                <tr key={r.id}>
                  <td><strong>{r.name}</strong><div className="muted">{r.floor}</div></td>
                  <td>{r.capacity}</td>
                  <td>{r.amenities}</td>
                  <td><Badge tone={r.active ? "ok" : "neutral"}>{r.active ? "Active" : "Retired"}</Badge></td>
                  <td><div className="actions" style={{ marginTop: 0 }}>
                    <button className="btn" onClick={() => setEditing(r)}>Edit</button>
                    <button className="btn" onClick={() => setActive(r, !r.active)}>{r.active ? "Retire" : "Reactivate"}</button>
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editing && (
        <RoomForm room={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={(text) => {
          setEditing(null);
          onNotice({ kind: "ok", text });
          rooms.reload();
          onChange();
        }} />
      )}
    </>
  );
}

function RoomForm({ room, onClose, onSaved }: { room: Room | null; onClose: () => void; onSaved: (text: string) => void }) {
  const [form, setForm] = useState({ name: room?.name ?? "", capacity: room?.capacity ?? 6, floor: room?.floor ?? "",
    amenities: room?.amenities ?? "" });
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      if (room) await api(`/rooms/${room.id}`, { method: "PUT", body: JSON.stringify(form) });
      else await post("/rooms", form);
      onSaved(room ? `${form.name} updated.` : `${form.name} added.`);
    } catch (exc) {
      setError((exc as Error).message);
    }
  }

  return (
    <Modal title={room ? `Edit ${room.name}` : "Add a room"} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        {error && <Banner notice={{ kind: "error", text: error }} onClose={() => setError(null)} />}
        <label>Name<input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
        <div className="two">
          <label>Capacity<input type="number" min={1} max={500} required value={form.capacity}
            onChange={(e) => setForm({ ...form, capacity: Number(e.target.value) })} /></label>
          <label>Floor<input value={form.floor} onChange={(e) => setForm({ ...form, floor: e.target.value })} /></label>
        </div>
        <label>Amenities<input value={form.amenities} onChange={(e) => setForm({ ...form, amenities: e.target.value })} /></label>
        <div className="actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button className="btn primary">{room ? "Save changes" : "Add room"}</button>
        </div>
      </form>
    </Modal>
  );
}
