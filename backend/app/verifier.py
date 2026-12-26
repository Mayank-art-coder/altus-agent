"""Guardrail between model and tools: the model proposes, this code checks before anything runs."""
import json
import re

from app.config import DEPARTMENTS, MONTHS

THRESHOLD_OPS = {"below", "at_most", "above", "at_least"}


# This agent is read-only. Requests to change data or contact people are refused whatever the model says.
ACTION_WORDS = re.compile(r"\b(delete|remove|erase|modify|update|change|edit|fire|terminate|email|mail|send|message)\b")


class PlanError(ValueError):
    pass


def parse_plan(raw: str) -> list:
    """Reads the first JSON array in the model output and checks its shape."""
    start = raw.find("[")
    if start < 0:
        raise PlanError("I could not turn that into a task. Try rephrasing it.")
    try:
        plan, _ = json.JSONDecoder().raw_decode(raw[start:])
    except json.JSONDecodeError:
        raise PlanError("I could not turn that into a task. Try rephrasing it.")
    if not isinstance(plan, list) or not plan or not all(
            isinstance(s, list) and s and isinstance(s[0], str) for s in plan):
        raise PlanError("The model produced a plan in the wrong shape.")
    return plan


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


ARG_RULES = {
    "load": lambda a: a in ("attendance", "employees"),
    "month": lambda a: a in MONTHS.values(),
    "attendance_rate": None,
    "department": lambda a: a in DEPARTMENTS,
    "below": lambda a: _is_number(a) and 0 <= a <= 100,
    "at_most": lambda a: _is_number(a) and 0 <= a <= 100,
    "above": lambda a: _is_number(a) and 0 <= a <= 100,
    "at_least": lambda a: _is_number(a) and 0 <= a <= 100,
    "sort": lambda a: a in ("asc", "desc"),
    "limit": lambda a: isinstance(a, int) and not isinstance(a, bool) and 1 <= a <= 1000,
    "by_department": None,
    "report": None,
}


def validate(plan: list) -> None:
    """Whitelist of operations and argument types. No write or delete operation exists."""
    for step in plan:
        op, args = step[0], step[1:]
        if op not in ARG_RULES:
            raise PlanError(f"Unknown operation: {op}")
        rule = ARG_RULES[op]
        if rule is None and args:
            raise PlanError(f"'{op}' takes no argument")
        if rule is not None and (len(args) != 1 or not rule(args[0])):
            raise PlanError(f"Invalid argument for '{op}': {args}")
    ops = [s[0] for s in plan]
    if ops[0] != "load" or ops.count("load") != 1 or ops[-1] != "report":
        raise PlanError("A plan must load one dataset first and finish with a report.")
    needs_rate = THRESHOLD_OPS | {"month", "sort"}
    if plan[0][1] == "employees" and needs_rate & set(ops):
        raise PlanError("Attendance filters need the attendance dataset.")
    if plan[0][1] == "attendance":
        if "attendance_rate" not in ops:
            raise PlanError("Attendance analysis must calculate the attendance rate.")
        rate_at = ops.index("attendance_rate")
        for i, op in enumerate(ops):
            if op == "month" and i > rate_at:
                raise PlanError("The month filter must come before the calculation.")
            if op in THRESHOLD_OPS | {"sort", "department", "limit", "by_department"} and i < rate_at:
                raise PlanError(f"'{op}' must come after the calculation.")


def ground(plan: list, instruction: str) -> tuple[list, list]:
    """Checks that the plan matches what the user actually said. Returns (plan, warnings)."""
    text = instruction.lower()
    plan = [list(s) for s in plan]
    warnings = []
    if ACTION_WORDS.search(text):
        raise PlanError("I can only read and report on the data. I cannot change records or contact anyone.")

    percents = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*(?:%|percent)", text)]
    thresholds = [s for s in plan if s[0] in THRESHOLD_OPS]
    if len(percents) > 1 or len(thresholds) > 1:
        raise PlanError("I support one attendance threshold per request.")
    if percents and not thresholds:
        raise PlanError("You gave a percentage but I did not understand how to apply it. Say 'below 80%' or 'above 90%'.")
    if thresholds:
        value = float(thresholds[0][1])
        if percents and value != percents[0]:
            fixed = int(percents[0]) if percents[0].is_integer() else percents[0]
            warnings.append(f"Model read the threshold as {thresholds[0][1]}; corrected to {fixed} from your text.")
            thresholds[0][1] = fixed
        elif not percents and value not in [float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)]:
            raise PlanError("Please state the attendance threshold as a number, for example 'below 80%'.")

    mentioned = [d for d in DEPARTMENTS if re.search(rf"\b{d.lower()}\b", text)]
    planned = [s[1] for s in plan if s[0] == "department"]
    if len(mentioned) > 1:
        raise PlanError("I can filter one department at a time. Ask for a department breakdown to compare them.")
    if mentioned != planned:
        raise PlanError(f"The plan's department {planned or 'none'} does not match your request {mentioned or 'none'}.")

    months = [code for name, code in MONTHS.items() if name in text]
    if months != [s[1] for s in plan if s[0] == "month"]:
        raise PlanError("The month in the plan does not match your request. Use September, October or November.")

    for s in plan:
        if s[0] == "limit" and str(s[1]) not in re.findall(r"\d+", text):
            raise PlanError("Please give the number of results as digits, for example 'show only 5'.")
    return plan, warnings
