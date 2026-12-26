"""Flexible HR requests. Rule-based router + tools, used before the trained planner."""
import math, re
import pandas as pd
from app import desk
from app.config import DATA_DIR, DEPARTMENTS
from app.verifier import PlanError

MONTH_RE = {"2026-09": r"\bsep(t|tember)?\b", "2026-10": r"\boct(ober)?\b", "2026-11": r"\bnov(ember)?\b"}

def route(text):
    """Returns a plan, or None so the trained model handles it."""
    t = text.lower()
    if re.search(r"\b(send|delete|remove|erase|fire|terminate|update|change|modify)\b", t):
        return None  # the guardrail refuses these
    if re.search(r"\b(email|mail|message)\b", t) and "draft" not in t:
        return None
    dept = next((d for d in DEPARTMENTS if re.search(rf"\b{d.lower()}\b", t)), None)
    month = next((m for m, p in MONTH_RE.items() if re.search(p, t)), None)
    pct = re.search(r"(\d+)\s*(?:%|percent)", t)
    pct = min(int(pct[1]), 100) if pct else None
    if re.search(r"\b(january|february|march|april|june|july|august|december)\b", t) and not re.search(r"\bleaves?\b", t):
        raise PlanError("Attendance data covers September to November 2026 only.")
    load = [["load", "attendance"]]
    dep = [["department", dept]] if dept else []
    end = [["report"]]
    if re.search(r"\bleaves?\b", t):
        return load + [["leave", text]] + end
    if re.search(r"drop|declin|trend|repeat|fall(en|ing)?\b|next month|make up|balance|recover", t):
        return load + [["trend", month or "2026-11"]] + dep + end
    month_step = [["month", month]] if month else []
    base = load + month_step + [["attendance_rate"]] + dep
    if re.search(r"warn|notice|escalat|tier|\bpip\b|draft|follow.?up", t):
        return base + [["tiers", pct or 85]] + end
    if re.search(r"recogni|reward|certificate|award|perfect|streak|shout|appreciat", t):
        return base + [["at_least", pct or (100 if "perfect" in t else 95)], ["sort", "desc"]] + end
    low = re.search(r"lowest|lower(?! than)|less attendance|least|worst|poorest|minimum|bottom", t)
    high = re.search(r"highest|best|maximum|\btop\b|most regular", t)
    if (low or high) and pct is None:
        order = [["sort", "asc" if low else "desc"]]
        if re.search(r"(which|what) (department|team)", t):
            return base + [["by_department"]] + end
        n = re.search(r"(?:top|bottom|lowest|highest|best|worst|show)\s+(\d+)", t) or re.search(r"(\d+)\s+(?:employees|people)", t)
        return base + order + [["limit", int(n[1]) if n else 5]] + end
    return None

def monthly():
    r = pd.read_csv(DATA_DIR / "attendance.csv")
    r = r.assign(p=r.status.eq("Present"), m=r.date.str[:7])
    return r.groupby(["employee_id", "m"]).p.agg(["sum", "count"])

def trend(ctx, month):
    g = monthly()
    rate = (g["sum"] / g["count"] * 100).round(2).unstack()
    months = list(rate.columns)
    if months.index(month) == 0:
        raise ValueError("No earlier month to compare with. Ask for October or November.")
    prev = months[months.index(month) - 1]
    rows = []
    for e in ctx["employees"].itertuples():
        a, b = rate.loc[e.employee_id, prev], rate.loc[e.employee_id, month]
        drop, repeat = round(float(a - b), 2), bool(a < 80 and b < 80)
        if drop < 10 and not repeat and b >= 80:
            continue
        present, days = g.loc[(e.employee_id, month)]
        need = max(0, math.ceil(0.8 * (days + 22) - present))
        rows.append({"employee_id": e.employee_id, "name": e.name, "department": e.department,
                     "previous_pct": float(a), "attendance_pct": float(b), "drop_points": drop,
                     "flag": "Repeat low" if repeat else "Sharp drop" if drop >= 10 else "Below 80%",
                     "days_needed_next_month": f"{need} of 22" if need <= 22 else "Over 22 (needs longer)"})
    ctx["records"] = pd.read_csv(DATA_DIR / "attendance.csv").query("date.str.startswith(@month)", engine="python")
    ctx["table"] = pd.DataFrame(rows, columns=["employee_id", "name", "department", "previous_pct", "attendance_pct",
                                               "drop_points", "flag", "days_needed_next_month"]).sort_values("drop_points", ascending=False)
    return f"{len(rows)} employees flagged, {prev} vs {month}"

def leaves():
    return pd.DataFrame(desk.query("SELECT * FROM leaves"))

def tiers(ctx, top):
    t = ctx["table"][ctx["table"].attendance_pct < top].sort_values("attendance_pct").copy()
    held = set(leaves().query("status != 'Denied' and type != 'Casual'").employee_id)
    t["tier"] = ["PIP escalation" if p < 65 else "Formal review" if p < 75 else "Informal check-in" for p in t.attendance_pct]
    t["action"] = ["HOLD: HR to check leave" if i in held else "Draft ready" for i in t.employee_id]
    ctx["table"] = t
    ctx["drafts"] = [
        f"### DRAFT (not sent): {r['name']} ({r.employee_id})\n\nSubject: Attendance {r.tier.lower()}\n\n"
        f"Dear {r['name']},\n\nYour recorded attendance is {r.attendance_pct}% "
        f"({r.days_present} of {r.working_days} working days). We would like to meet to understand the reasons "
        "and agree on support and next steps. If any record is wrong, please tell us.\n\nRegards,\nHR Team"
        for _, r in t[t.action == "Draft ready"].iterrows()]
    return f"{len(t)} employees below {top}%: {len(ctx['drafts'])} drafts, {len(t) - len(ctx['drafts'])} held for leave check"

def leave(ctx, query):
    q, emp = query.lower(), ctx["employees"]
    words = set(re.findall(r"[a-z0-9]+", q))
    match = emp[[i.lower() in words or n.lower() in q for i, n in zip(emp.employee_id, emp.name)]]
    dept = next((d for d in DEPARTMENTS if re.search(rf"\b{d.lower()}\b", q)), None)
    if match.empty:
        match = emp[[n.split()[0].lower() in words for n in emp.name]]
    named = not match.empty
    if dept and named:
        match = match[match.department == dept]
        if match.empty:
            raise ValueError(f"No employee with that name in {dept}.")
    elif dept:
        emp = emp[emp.department == dept]
    if not named and not dept and not re.search(r"\b(all|everyone|who|list)\b", q):
        raise ValueError("Employee not found. Give the full name or ID, for example E002.")
    found = (match if named else emp).merge(leaves(), on="employee_id")
    if found.empty:
        raise ValueError("No leave application on file for this request.")
    ctx["table"] = found[["id", "employee_id", "name", "department", "type", "start", "end", "status"]]
    ctx["kind"] = "leave"
    return f"{len(ctx['table'])} leave records" + ("" if not named else f" for {', '.join(match.name + ' (' + match.employee_id + ')')}")
