"""Compact JSON form of a plan, shared by the data generator and the planner."""
import json


def encode_plan(plan: list) -> str:
    return json.dumps(plan, separators=(",", ":"))
