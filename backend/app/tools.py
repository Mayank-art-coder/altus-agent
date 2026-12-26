"""The locally implemented functions the agent can execute. Real work happens here, not in the model."""
import pandas as pd

from app import desk, hr
from app.config import DATA_DIR, REPORT_DIR

OPERATORS = {"below": "<", "at_most": "<=", "above": ">", "at_least": ">="}
MASKS = {"below": lambda s, n: s < n, "at_most": lambda s, n: s <= n,
         "above": lambda s, n: s > n, "at_least": lambda s, n: s >= n}


def load(ctx, dataset):
    employees = pd.read_csv(DATA_DIR / "employees.csv")
    ctx["employees"] = employees
    if dataset == "attendance":
        ctx["records"] = pd.read_csv(DATA_DIR / "attendance.csv")
        return f"Loaded {len(ctx['records'])} attendance records for {len(employees)} employees"
    ctx["table"] = employees.copy()
    return f"Loaded {len(employees)} employees"


def month(ctx, value):
    ctx["records"] = ctx["records"][ctx["records"]["date"].str.startswith(value)]
    if ctx["records"].empty:
        raise ValueError(f"No attendance records for {value}")
    return f"Kept {len(ctx['records'])} records from {value}"


def attendance_rate(ctx):
    r = ctx["records"]
    stats = r.assign(present=r["status"].eq("Present")).groupby("employee_id")["present"].agg(["sum", "count"])
    stats["attendance_pct"] = (stats["sum"] / stats["count"] * 100).round(2)
    stats = stats.rename(columns={"sum": "days_present", "count": "working_days"}).reset_index()
    ctx["table"] = ctx["employees"].merge(stats, on="employee_id")
    return f"Calculated attendance for {len(ctx['table'])} employees"


def department(ctx, name):
    ctx["table"] = ctx["table"][ctx["table"]["department"] == name]
    return f"{len(ctx['table'])} employees in {name}"


def threshold(op):
    def run(ctx, n):
        ctx["high"] = op in ("above", "at_least")
        ctx["table"] = ctx["table"][MASKS[op](ctx["table"]["attendance_pct"], n)]
        return f"{len(ctx['table'])} employees with attendance {OPERATORS[op]} {n}%"
    return run


def sort(ctx, order):
    ctx["high"] = order == "desc"
    ctx["table"] = ctx["table"].sort_values("attendance_pct", ascending=order == "asc")
    return f"Sorted {'lowest' if order == 'asc' else 'highest'} first"


def limit(ctx, n):
    ctx["table"] = ctx["table"].head(n)
    return f"Kept {len(ctx['table'])} rows"


def by_department(ctx):
    grouped = ctx["table"].groupby("department")
    summary = grouped.size().rename("employees").to_frame()
    if "attendance_pct" in ctx["table"]:
        summary["avg_attendance_pct"] = grouped["attendance_pct"].mean().round(2)
    ctx["by_department"] = summary.reset_index()
    return f"Summarised {len(summary)} departments"


def report(ctx):
    table = ctx["table"]
    summary = {"matched_employees": int(len(table)), "total_employees": int(len(ctx["employees"]))}
    if "attendance_pct" in table and len(table):
        summary["average_attendance_pct"] = round(float(table["attendance_pct"].mean()), 2)
        high = ctx.get("high", False)
        best = table["attendance_pct"].max() if high else table["attendance_pct"].min()
        names = [f"{r['name']} ({r['department']})" for _, r in table[table["attendance_pct"] == best].iterrows()]
        summary["highest" if high else "lowest"] = f"{', '.join(names)}: {best}%"
        if high:
            summary["recommendation"] = f"Send certificate to {', '.join(names)}"
    records, month = ctx.get("records"), None
    if records is not None and len(records) and ctx.get("kind") != "leave":
        a, b = records["date"].min(), records["date"].max()
        summary = {"period": f"{desk.nice(a)} to {desk.nice(b)}", **summary}
        month = a[:7] if a[:7] == b[:7] else None
    result = {"summary": summary, "rows": table.to_dict(orient="records")}
    result["kind"] = ctx.get("kind") or ("high" if ctx.get("high") else "low")
    result["month"] = month
    if "by_department" in ctx:
        result["by_department"] = ctx["by_department"].to_dict(orient="records")

    REPORT_DIR.mkdir(exist_ok=True)
    table.to_csv(REPORT_DIR / f"{ctx['task_id']}.csv", index=False)
    lines = [f"# Report {ctx['task_id']}", "", f"Request: {ctx['instruction']}", "", "## Summary"]
    lines += [f"- {k.replace('_', ' ')}: {v}" for k, v in summary.items()]
    for title, rows in [("By department", result.get("by_department")), ("Employees", result["rows"])]:
        if rows:
            cols = list(rows[0])
            lines += ["", f"## {title}", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
            lines += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for r in rows]
    if ctx.get("drafts"):
        lines += ["", "## Notice drafts (review before use)", "", "\n\n".join(ctx["drafts"])]
    (REPORT_DIR / f"{ctx['task_id']}.md").write_text("\n".join(lines) + "\n")
    ctx["result"] = result
    return "Report generated"


TOOLS = {"load": load, "month": month, "attendance_rate": attendance_rate, "department": department,
         "below": threshold("below"), "at_most": threshold("at_most"), "above": threshold("above"),
         "at_least": threshold("at_least"), "sort": sort, "limit": limit,
         "by_department": by_department, "trend": hr.trend, "tiers": hr.tiers, "leave": hr.leave, "report": report}
