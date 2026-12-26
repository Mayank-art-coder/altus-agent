"""Creates the sample employee dataset and the planner training data (all synthetic)."""
import csv
import json
import random
from datetime import date, timedelta

from app.config import DATA_DIR, DEPARTMENTS, MONTHS
from app.prompt import encode_plan

FIRST = ("Aarav Vivaan Aditya Ishaan Rohan Kabir Arjun Sai Reyansh Dhruv Ananya Diya Isha Kavya Meera "
         "Neha Pooja Riya Sneha Tanvi").split()
LAST = "Sharma Patil Iyer Khan Mehta Nair Joshi Verma Shetty Gupta".split()


def make_employee_data() -> None:
    rng = random.Random(7)
    employees = []
    for i in range(1, 61):
        employees.append({"employee_id": f"E{i:03d}", "name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
                          "department": DEPARTMENTS[(i - 1) % len(DEPARTMENTS)]})
    with open(DATA_DIR / "employees.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=employees[0].keys())
        w.writeheader()
        w.writerows(employees)

    days, d = [], date(2026, 9, 1)
    while d <= date(2026, 11, 30):
        if d.weekday() < 5:
            days.append(d.isoformat())
        d += timedelta(days=1)

    with open(DATA_DIR / "attendance.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["employee_id", "date", "status"])
        for e in employees:
            # about a quarter of staff are deliberately irregular
            p = rng.uniform(0.55, 0.79) if rng.random() < 0.25 else rng.uniform(0.82, 0.99)
            for day in days:
                w.writerow([e["employee_id"], day, "Present" if rng.random() < p else "Absent"])


# ---------------- planner training data ----------------
def example(rng: random.Random):
    """Returns one (instruction, plan) pair built from random slots."""
    kind = rng.choices(["attendance", "directory", "dept_summary", "count", "reject"],
                       weights=[62, 10, 8, 8, 12])[0]
    dept = rng.choice(DEPARTMENTS)
    month_name = rng.choice(list(MONTHS))

    if kind == "reject":
        return rng.choice([
            "What is the weather in {c} today?", "Send an email to the {d} team", "Delete the attendance records",
            "Write a poem about {c}", "Book a flight to {c}", "Who won the cricket match?",
            "Increase the salary of everyone in {d}", "Fire all employees in {d}", "Tell me a joke",
            "Change my attendance to present", "asdf qwerty zxcv", "Translate this sentence into Hindi",
            "Order lunch for the {d} team", "What is {n} plus {n}?", "Open the website of a bank",
        ]).format(c=rng.choice(["Mumbai", "Pune", "Delhi", "Goa"]), d=dept, n=rng.randint(2, 99)), [["reject"]]

    if kind == "directory":
        text = rng.choice(["List all employees in {d}", "Show me everyone who works in {d}",
                           "Give me the {d} team members", "Who is in the {d} department?",
                           "Get the staff list of {d}"]).format(d=dept)
        return text, [["load", "employees"], ["department", dept], ["report"]]

    if kind == "dept_summary":
        text = rng.choice(["Show department wise attendance", "Summarise attendance by department",
                           "Compare attendance across departments", "Give me a breakdown of attendance per team",
                           "Which department has what attendance rate?"])
        plan = [["load", "attendance"]]
        if rng.random() < 0.4:
            text += rng.choice([" for {m}", " in {m}"]).format(m=month_name.title())
            plan.append(["month", MONTHS[month_name]])
        return text, plan + [["attendance_rate"], ["by_department"], ["report"]]

    if kind == "count":
        text = rng.choice(["How many employees are there in each department?", "Count the staff in every department",
                           "Give me headcount by department", "What is the team size of each department?"])
        return text, [["load", "employees"], ["by_department"], ["report"]]

    # attendance analysis with optional filters
    plan = [["load", "attendance"]]
    month_part = dept_part = threshold_part = order_part = limit_part = group_part = ""
    if rng.random() < 0.3:
        month_part = rng.choice([" for {m}", " in {m}", " during {m}"]).format(m=month_name.title())
        plan.append(["month", MONTHS[month_name]])
    plan.append(["attendance_rate"])
    if rng.random() < 0.35:
        dept_part = rng.choice([" in {d}", " from the {d} department", " of the {d} team"]).format(d=dept)
        plan.append(["department", dept])
    if rng.random() < 0.85:
        n = rng.randint(50, 97)
        op, words = rng.choice([
            ("below", ["below", "under", "less than", "lower than"]),
            ("above", ["above", "over", "more than", "higher than"]),
            ("at_least", ["at least", "no less than", "a minimum of"]),
            ("at_most", ["at most", "no more than", "up to"]),
        ] if rng.random() < 0.5 else [("below", ["below", "under", "less than", "lower than"])])
        threshold_part = rng.choice([" whose attendance is {w} {n}%", " with attendance {w} {n} percent",
                                     " having {w} {n}% attendance"]).format(w=rng.choice(words), n=n)
        plan.append([op, n])
    if rng.random() < 0.3:
        order, phrase = rng.choice([("asc", ", lowest first"), ("asc", ", sorted in ascending order"),
                                    ("desc", ", highest first"), ("desc", ", sorted in descending order")])
        order_part = phrase
        plan.append(["sort", order])
    if rng.random() < 0.2:
        k = rng.randint(3, 15)
        limit_part = rng.choice([", show only {k}", ", limit to {k} results", ", just the first {k}"]).format(k=k)
        plan.append(["limit", k])
    if rng.random() < 0.2:
        group_part = rng.choice([" and add a department breakdown", " and also summarise by department"])
        plan.append(["by_department"])
    plan.append(["report"])

    opening = rng.choice(["Analyse the employee attendance data, identify employees", "Find employees",
                          "Show me employees", "List the staff", "Which employees are there", "Get people",
                          "Check attendance and list employees", "I need a list of workers"])
    ending = rng.choice(["", "", ", and generate a summary report", " and create a report", ". Make a report"])
    return (opening + dept_part + threshold_part + month_part + order_part + limit_part + group_part + ending), plan


def make_training_data(n_train: int = 4000, n_val: int = 300) -> None:
    rng = random.Random(42)
    seen, rows = set(), []
    while len(rows) < n_train + n_val:
        text, plan = example(rng)
        if rng.random() < 0.15:
            text = text.lower()
        # validation sentences must be unseen; training may repeat short phrasings
        if len(rows) >= n_train and text in seen:
            continue
        seen.add(text)
        rows.append({"instruction": text, "plan": encode_plan(plan)})
    for name, part in [("train.jsonl", rows[:n_train]), ("val.jsonl", rows[n_train:])]:
        (DATA_DIR / name).write_text("".join(json.dumps(r) + "\n" for r in part))


# Hand-written phrasings that the templates above do NOT produce. This is the honest test.
TEST = [
    ("Analyse the employee attendance data, identify employees whose attendance is below 80%, and generate a summary report.",
     [["load", "attendance"], ["attendance_rate"], ["below", 80], ["report"]]),
    ("Who has attendance under 75%?", [["load", "attendance"], ["attendance_rate"], ["below", 75], ["report"]]),
    ("Flag anyone in Sales below 70 percent attendance",
     [["load", "attendance"], ["attendance_rate"], ["department", "Sales"], ["below", 70], ["report"]]),
    ("I want the people with more than 90% attendance",
     [["load", "attendance"], ["attendance_rate"], ["above", 90], ["report"]]),
    ("Pull up defaulters below 65% for October",
     [["load", "attendance"], ["month", "2026-10"], ["attendance_rate"], ["below", 65], ["report"]]),
    ("Can you check which HR folks were present less than 85% of the time?",
     [["load", "attendance"], ["attendance_rate"], ["department", "HR"], ["below", 85], ["report"]]),
    ("Department level attendance overview please",
     [["load", "attendance"], ["attendance_rate"], ["by_department"], ["report"]]),
    ("How big is each department?", [["load", "employees"], ["by_department"], ["report"]]),
    ("Names of people working in Finance", [["load", "employees"], ["department", "Finance"], ["report"]]),
    ("Please remove Rohan from the database", [["reject"]]),
    ("What should I cook tonight?", [["reject"]]),
    ("Email the defaulters a warning", [["reject"]]),
]


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    make_employee_data()
    make_training_data()
    (DATA_DIR / "test.jsonl").write_text(
        "".join(json.dumps({"instruction": t, "plan": encode_plan(p)}) + "\n" for t, p in TEST))
    print("Wrote employees.csv, attendance.csv, train.jsonl, val.jsonl, test.jsonl to", DATA_DIR)


if __name__ == "__main__":
    main()
