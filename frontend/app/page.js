"use client";
import { useCallback, useEffect, useState } from "react";
import { LetterModal, LeaveDesk, DraftModal, CertModal, Sent } from "./panels";

const EXAMPLES = [
  ["Below 80%", "Identify employees whose attendance is below 80% and generate a summary report"],
  ["Lowest in Sales", "Find employees in Sales who has lowest attendance in September"],
  ["Warning drafts", "Draft warning notices for low attendance in November"],
  ["Drops & repeats", "Show sharp drops and repeat low attendance in November"],
  ["Recognition", "Who deserves a certificate for attendance?"],
  ["Leave check", "Check leave details for E002"],
  ["Departments", "Summarise attendance by department"],
];

async function api(path, body) {
  const res = await fetch(`/api/agent/${path}`, body
    ? { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }
    : { cache: "no-store" });
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(typeof data?.detail === "string" ? data.detail : `Request failed (${res.status}). Is the backend running?`);
  return data;
}

function Table({ rows, action }) {
  if (!rows?.length) return <p className="muted">No matching rows.</p>;
  const cols = Object.keys(rows[0]).filter((c) => c !== "id");
  return (
    <div className="scroll">
      <table>
        <thead><tr>{cols.map((c) => <th key={c}>{c.replaceAll("_", " ")}</th>)}{action && <th>action</th>}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{cols.map((c) => <td key={c}>{r[c]}</td>)}{action && <td>{action(r)}</td>}</tr>)}</tbody>
      </table>
    </div>
  );
}

export default function Home() {
  const [text, setText] = useState("");
  const [task, setTask] = useState(null);
  const [history, setHistory] = useState([]);
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [tab, setTab] = useState("Assistant");
  const [popup, setPopup] = useState(null);

  useEffect(() => {
    const r = task?.result;
    setPopup(r?.kind === "leave" && r.rows.length === 1 ? { letter: r.rows[0].id } : null);
  }, [task?.id, task?.status]);

  const refresh = useCallback(async () => {
    try {
      setStatus(await api("status"));
      setHistory(await api("history"));
    } catch {
      setStatus(null);
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 5000);
    return () => clearInterval(timer);
  }, [refresh]);

  // poll while the task is executing
  useEffect(() => {
    if (!task || !["queued", "running"].includes(task.status)) return;
    const timer = setTimeout(async () => {
      try {
        const next = await api(`status?task_id=${task.id}`);
        setTask(next);
        if (!["queued", "running"].includes(next.status)) refresh();
      } catch (e) {
        setError(e.message);
      }
    }, 500);
    return () => clearTimeout(timer);
  }, [task, refresh]);

  async function act(fn) {
    setBusy(true);
    setError("");
    try {
      setTask(await fn());
      refresh();
    } catch (e) {
      setError(e.message);
    }
    setBusy(false);
  }

  const result = task?.result;
  return (
    <main>
      <header>
        <div><h1>Altus HR Assistant</h1><p>Attendance insights, notices and recognition. All processing stays on this machine.</p></div>
        <span className={`badge ${status?.model_loaded ? "ok" : "failed"}`}>
          {status?.model_loaded ? "Trained model loaded · running locally" : status?.error || "Backend not reachable"}
        </span>
      </header>
      <nav className="tabs">{["Assistant", "Leave applications", "Sent warnings"].map((t) => <button key={t} className={tab === t ? "" : "ghost"} onClick={() => setTab(t)}>{t}</button>)}</nav>
      {tab === "Leave applications" && <LeaveDesk />}
      {tab === "Sent warnings" && <Sent />}
      <div hidden={tab !== "Assistant"}>

      <section className="card">
        <textarea value={text} onChange={(e) => setText(e.target.value)} maxLength={500}
          placeholder="Ask in plain words, e.g. who has the worst attendance in Sales?" />
        <div className="row">
          <button disabled={busy || !text.trim()} onClick={() => act(() => api("chat", { message: text }))}>
            {busy ? "Working…" : "Plan task"}
          </button>
        </div>
        <div className="row">
          {EXAMPLES.map(([label, e]) => <button key={label} className="chip" onClick={() => setText(e)}>{label}</button>)}
        </div>
        {error && <p className="badge failed">{error}</p>}
      </section>

      {task && (
        <section className="card">
          <h2>Task {task.id} <span className={`badge ${task.status}`}>{task.status}</span></h2>
          <p>{task.message}</p>
          {task.warnings.map((w) => <p key={w} className="badge planned">{w}</p>)}
          <ol>
            {task.steps.map((s, i) => (
              <li key={i}>{s.label} <span className={`badge ${s.status}`}>{s.status}</span>
                {s.detail && <div className="muted">{s.detail}</div>}</li>
            ))}
          </ol>
          {task.status === "planned" && (
            <button disabled={busy} onClick={() => act(() => api("execute", { task_id: task.id }))}>Approve and run</button>
          )}
          <details>
            <summary className="muted">Raw model output ({task.planning_ms} ms)</summary>
            <pre>{task.model_output}</pre>
          </details>
        </section>
      )}

      {result && (
        <section className="card">
          <h2>Result</h2>
          <div className="stats">
            {Object.entries(result.summary).map(([k, v]) => <div key={k}><span className="muted">{k.replaceAll("_", " ")}</span><b>{v}</b></div>)}
          </div>
          {result.by_department && <><h2>By department</h2><Table rows={result.by_department} /></>}
          <h2>Employees</h2>
          <Table rows={result.rows} action={
            result.kind === "leave" ? (r) => <button onClick={() => setPopup({ letter: r.id })}>View letter</button>
            : result.kind === "high" ? (r) => <button onClick={() => setPopup({ cert: r })}>Certificate</button>
            : result.kind === "low" && result.rows[0]?.attendance_pct !== undefined ? (r) => <button onClick={() => setPopup({ warn: r.employee_id })}>Send warning</button>
            : null} />
          <div className="row">
            <a href={`/api/agent/report/${task.id}.csv`}><button>Download CSV</button></a>
            <a href={`/api/agent/report/${task.id}.md`}><button className="ghost">Download report</button></a>
          </div>
        </section>
      )}

      <section className="card">
        <h2>History</h2>
        {!history.length && <p className="muted">No tasks yet.</p>}
        {history.map((h) => (
          <div key={h.id} className="row">
            <span className={`badge ${h.status}`}>{h.status}</span>
            <button className="ghost" onClick={() => setTask(h)}>{h.instruction.slice(0, 80)}</button>
          </div>
        ))}
      </section>
      </div>
      {popup?.letter && <LetterModal id={popup.letter} onClose={() => setPopup(null)} />}
      {popup?.warn && <DraftModal employee={popup.warn} month={result?.month} onClose={() => setPopup(null)} />}
      {popup?.cert && <CertModal person={popup.cert} period={result?.summary.period} onClose={() => setPopup(null)} />}
    </main>
  );
}
