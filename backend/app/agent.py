"""Agent: understand (model) -> verify (guardrail) -> execute (tools) -> report."""
import logging
import time
import uuid
from datetime import datetime, timezone

from app import db, hr
from app.tools import TOOLS
from app.verifier import PlanError, ground, parse_plan, validate

log = logging.getLogger("agent")
HELP = ("I can only analyse the employee dataset: attendance thresholds, departments, months "
        "(Sep to Nov 2026), lowest/highest, trends, warning drafts, recognition and leave records.")


def describe(step: list) -> str:
    text = {"load": "Load the {} dataset", "month": "Keep records from {}", "attendance_rate": "Calculate attendance %",
            "department": "Filter department: {}", "below": "Keep attendance below {}%",
            "at_most": "Keep attendance at most {}%", "above": "Keep attendance above {}%",
            "at_least": "Keep attendance at least {}%", "sort": "Sort {}", "limit": "Keep first {} rows",
            "by_department": "Summarise by department", "report": "Generate report",
            "trend": "Compare {} with the previous month", "tiers": "Tier employees below {}% and draft notices",
            "leave": "Look up leave records"}[step[0]]
    return text.format(*step[1:])


def plan_task(instruction: str, planner) -> dict:
    task = {"id": uuid.uuid4().hex[:10], "created": datetime.now(timezone.utc).isoformat(),
            "instruction": instruction, "status": "planned", "steps": [], "warnings": [],
            "message": "", "model_output": "", "result": None}
    started = time.time()
    try:
        plan = hr.route(instruction)
        if plan:
            task["model_output"] = "Handled by HR rule router"
        else:
            task["model_output"] = planner.generate(instruction)
            plan = parse_plan(task["model_output"])
            if plan == [["reject"]]:
                raise PlanError(HELP)
            plan, task["warnings"] = ground(plan, instruction)
            validate(plan)
        task["steps"] = [{"op": s[0], "args": s[1:], "label": describe(s), "status": "pending", "detail": ""}
                         for s in plan]
        task["message"] = f"I broke this into {len(plan)} steps. Review them, then run."
    except PlanError as exc:
        task.update(status="rejected", message=str(exc))
    task["planning_ms"] = int((time.time() - started) * 1000)
    log.info("task=%s status=%s model_output=%r", task["id"], task["status"], task["model_output"])
    db.save(task)
    return task


def execute_task(task: dict) -> dict:
    ctx = {"task_id": task["id"], "instruction": task["instruction"]}
    task["status"] = "running"
    db.save(task)
    for step in task["steps"]:
        step["status"] = "running"
        db.save(task)
        try:
            step["detail"] = TOOLS[step["op"]](ctx, *step["args"])
            step["status"] = "done"
        except Exception as exc:
            log.exception("task=%s step=%s failed", task["id"], step["op"])
            step.update(status="failed", detail=str(exc))
            task.update(status="failed", message=f"Step '{step['label']}' failed: {exc}")
            db.save(task)
            return task
    n = ctx["result"]["summary"]["matched_employees"]
    task.update(status="completed", result=ctx["result"], message=f"Done. {n} employees matched.")
    db.save(task)
    return task
