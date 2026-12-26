"use client";
import { useCallback, useEffect, useState } from "react";

export async function call(path, body) {
  const res = await fetch(`/api/agent/${path}`, body
    ? { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }
    : { cache: "no-store" });
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(typeof data?.detail === "string" ? data.detail : "Request failed");
  return data;
}

export function Modal({ children, onClose }) {
  return (
    <div className="overlay"><div className="modal">
      <button className="close" onClick={onClose} aria-label="Close">✕</button>{children}
    </div></div>
  );
}

export function LetterModal({ id, onClose }) {
  const [l, setL] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(() => call("leaves").then((a) => setL(a.find((x) => x.id === id))).catch((e) => setError(e.message)), [id]);
  useEffect(() => { load(); }, [load]);
  const decide = (status) => call(`leaves/${id}`, { status }).then(load).catch((e) => setError(e.message));
  return (
    <Modal onClose={onClose}>
      {l && <>
        <h2>{l.name} · {l.department}</h2>
        <p><span className={`pill ${l.status}`}>{l.status}</span> {l.type} leave, {l.start} to {l.end}</p>
        <pre className="letter">{l.letter}</pre>
        {l.status === "Pending" && <div className="row">
          <button className="yes" onClick={() => decide("Approved")}>Approve</button>
          <button className="no" onClick={() => decide("Denied")}>Deny</button>
        </div>}
      </>}
      {error && <p>{error}</p>}
    </Modal>
  );
}

export function LeaveDesk() {
  const [rows, setRows] = useState([]);
  const [filter, setFilter] = useState("Pending");
  const [open, setOpen] = useState(null);
  const load = useCallback(() => call("leaves").then(setRows).catch(() => {}), []);
  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t); }, [load, open]);
  return (
    <section className="card">
      <div className="row">{["Pending", "Approved", "Denied"].map((s) => (
        <button key={s} className={filter === s ? "" : "ghost"} onClick={() => setFilter(s)}>{s} ({rows.filter((r) => r.status === s).length})</button>
      ))}</div>
      {rows.filter((r) => r.status === filter).map((r) => (
        <div key={r.id} className="item">
          <div><b>{r.name}</b> · {r.department}<br />{r.type} leave, {r.start} to {r.end}</div>
          <button onClick={() => setOpen(r.id)}>Read letter</button>
        </div>
      ))}
      {open && <LetterModal id={open} onClose={() => setOpen(null)} />}
    </section>
  );
}

export function DraftModal({ employee, month, onClose }) {
  const [d, setD] = useState(null);
  const [note, setNote] = useState("");
  const [sent, setSent] = useState(false);
  useEffect(() => {
    call(`draft?employee_id=${employee}${month ? `&month=${month}` : ""}`).then(setD).catch((e) => setNote(e.message));
  }, [employee, month]);
  const send = () => call("notices", { employee_id: d.employee_id, subject: d.subject, body: d.body })
    .then(() => { setSent(true); setNote(`Warning to ${d.name} recorded as sent. Use "Open in email" to deliver it.`); })
    .catch((e) => setNote(e.message));
  return (
    <Modal onClose={onClose}>
      <h2>Warning letter</h2>
      {d && <>
        {d.leave_pending && <p className="pill Pending">This employee has a pending leave request in this period. Decide it first.</p>}
        <input value={d.subject} onChange={(e) => setD({ ...d, subject: e.target.value })} />
        <textarea rows={16} value={d.body} onChange={(e) => setD({ ...d, body: e.target.value })} />
        <div className="row">
          <button disabled={sent || d.leave_pending} onClick={send}>{sent ? "Sent ✓" : "Send"}</button>
          <a href={`mailto:?subject=${encodeURIComponent(d.subject)}&body=${encodeURIComponent(d.body)}`}>Open in email</a>
        </div>
      </>}
      {note && <p className="toast">{note}</p>}
    </Modal>
  );
}

export function CertModal({ person, period, onClose }) {
  return (
    <Modal onClose={onClose}>
      <div className="certificate">
        <small>ALTUS</small>
        <h1>Employee of the Year</h1>
        <p>This certificate is proudly presented to</p>
        <h2>{person.name}</h2>
        <p>{person.department} Department</p>
        <p>for outstanding attendance of {person.attendance_pct}%<br />{period}</p>
        <div className="signs"><span>HR Manager</span><span>Director</span></div>
      </div>
      <div className="row"><button onClick={() => window.print()}>Print / Save as PDF</button></div>
    </Modal>
  );
}

export function Sent() {
  const [rows, setRows] = useState([]);
  useEffect(() => { call("notices").then(setRows).catch(() => {}); }, []);
  return (
    <section className="card">
      {!rows.length && <p>No warnings sent yet.</p>}
      {rows.map((r) => <details key={r.id}><summary>{r.subject} · {r.sent.replace("T", " ")}</summary><pre className="letter">{r.body}</pre></details>)}
    </section>
  );
}
