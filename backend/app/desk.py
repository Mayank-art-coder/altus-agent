"""Leave applications and warning notices, stored in SQLite."""
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
import math
import pandas as pd
from app.config import DATA_DIR, DB_PATH

SEED = [("E002", "Medical", "2026-11-02", "2026-11-06", "Approved", "a viral fever; my doctor advised rest"),
        ("E008", "Parental", "2026-10-05", "2026-10-16", "Approved", "the arrival of our child"),
        ("E014", "Casual", "2026-11-09", "2026-11-10", "Approved", "a family function"),
        ("E020", "Medical", "2026-09-14", "2026-09-18", "Pending", "a minor surgical procedure"),
        ("E005", "Casual", "2026-12-28", "2026-12-30", "Pending", "personal travel"),
        ("E023", "Medical", "2026-12-29", "2026-12-31", "Pending", "a scheduled medical check-up"),
        ("E033", "Casual", "2026-11-23", "2026-11-24", "Denied", "personal work")]

def nice(d):
    return date.fromisoformat(d).strftime("%d %b %Y")

def person(emp_id):
    e = pd.read_csv(DATA_DIR / "employees.csv").set_index("employee_id")
    if emp_id not in e.index:
        raise KeyError(emp_id)
    return e.loc[emp_id]

def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    with con:
        con.execute("CREATE TABLE IF NOT EXISTS leaves (id INTEGER PRIMARY KEY, employee_id TEXT, type TEXT, start TEXT, end TEXT, status TEXT, letter TEXT, decided TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS notices (id INTEGER PRIMARY KEY, employee_id TEXT, subject TEXT, body TEXT, sent TEXT)")
        if not con.execute("SELECT 1 FROM leaves").fetchone():
            for row in SEED:
                insert(con, *row)
    return con

def insert(con, emp_id, kind, start, end, status, reason):
    p = person(emp_id)
    letter = (f"To: HR Department\nSubject: Application for {kind.lower()} leave\n\nRespected Sir/Madam,\n\n"
              f"I request {kind.lower()} leave from {nice(start)} to {nice(end)} due to {reason}. "
              f"I will hand over pending work to my team.\n\nThank you,\n{p['name']}\n{emp_id}, {p.department}")
    con.execute("INSERT INTO leaves (employee_id,type,start,end,status,letter) VALUES (?,?,?,?,?,?)",
                (emp_id, kind, start, end, status, letter))

def query(sql, args=()):
    with closing(connect()) as con, con:
        return [dict(r) for r in con.execute(sql, args).fetchall()]

def leave_list():
    rows = query("SELECT * FROM leaves ORDER BY start DESC")
    for r in rows:
        p = person(r["employee_id"])
        r.update(name=p["name"], department=p.department)
    return rows

def apply(emp_id, kind, start, end, reason):
    with closing(connect()) as con, con:
        insert(con, emp_id, kind, start, end, "Pending", reason)

def decide(leave_id, status):
    with closing(connect()) as con, con:
        return con.execute("UPDATE leaves SET status=?, decided=? WHERE id=? AND status='Pending'",
                           (status, datetime.now().isoformat(timespec="seconds"), leave_id)).rowcount

def draft(emp_id, month=None):
    p = person(emp_id)
    r = pd.read_csv(DATA_DIR / "attendance.csv")
    r = r[r.employee_id == emp_id]
    if month:
        r = r[r.date.str.startswith(month)]
    excused, pending = set(), False
    for l in query("SELECT * FROM leaves WHERE employee_id=?", (emp_id,)):
        inside = [d for d in r.date if l["start"] <= d <= l["end"]]
        if inside and l["status"] == "Approved":
            excused.update(inside)
        pending |= bool(inside) and l["status"] == "Pending"
    absent = [d for d in r[r.status == "Absent"].date if d not in excused]
    present, total = int(r.status.eq("Present").sum()), len(r)
    pct = round(present / total * 100, 2)
    first = max(date.today(), date.fromisoformat(r.date.max())) + timedelta(days=1)
    sat = first + timedelta(days=(5 - first.weekday()) % 7)
    sats = [(sat + timedelta(weeks=i)).strftime("%d %b %Y") for i in range(min(len(absent), 4))]
    need = math.ceil(0.8 * (total + 22) - present)
    target = (f"at least {max(need, 18)} of the next 22 working days" if need <= 22
              else "all of the next 22 working days, followed by a further review")
    body = (f"Dear {p['name']},\n\nEmployee ID: {emp_id}\nDepartment: {p.department}\n"
            f"Review period: {nice(r.date.min())} to {nice(r.date.max())}\n\n"
            f"Your recorded attendance is {pct}% ({present} of {total} working days), and our expected minimum is 80%.\n\n"
            f"Absent dates (approved leave excluded): {', '.join(map(nice, absent)) or 'none'}\n\n"
            f"Proposed make-up Saturdays: {', '.join(sats) or 'not required'}\n"
            f"Please also attend {target}.\n\nIf any record is incorrect, or there are circumstances we should know about, "
            "please reply within 5 working days.\n\nRegards,\nHR Department")
    return {"employee_id": emp_id, "name": p["name"], "subject": f"Attendance warning: {p['name']} ({emp_id})",
            "body": body, "leave_pending": pending}
