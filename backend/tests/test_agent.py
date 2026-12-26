"""Tests the agent, guardrail, tools and API with a stub planner (no model needed)."""
import json
import os
import tempfile

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import DATA_DIR
from app.verifier import PlanError, ground, parse_plan, validate


class Stub:
    ready, error = True, None
    output = ""

    def load(self):
        pass

    def generate(self, _instruction):
        return self.output


main.planner = stub = Stub()
client = TestClient(main.app)
GOOD = [["load", "attendance"], ["attendance_rate"], ["below", 80], ["report"]]


def chat(message, plan):
    stub.output = plan if isinstance(plan, str) else json.dumps(plan)
    return client.post("/api/agent/chat", json={"message": message}).json()


def test_end_to_end_matches_independent_calculation():
    task = chat("Find employees below 80% attendance", GOOD)
    assert task["status"] == "planned"
    assert client.post("/api/agent/execute", json={"task_id": task["id"]}).status_code == 202
    done = client.get("/api/agent/status", params={"task_id": task["id"]}).json()
    assert done["status"] == "completed"
    records = pd.read_csv(DATA_DIR / "attendance.csv")
    rates = records.status.eq("Present").groupby(records.employee_id).mean() * 100
    assert {r["employee_id"] for r in done["result"]["rows"]} == set(rates[rates < 80].index)
    assert client.get(f"/api/agent/report/{task['id']}.csv").status_code == 200
    assert client.get(f"/api/agent/report/{task['id']}.md").status_code == 200


def test_cannot_run_twice_or_run_unknown_task():
    task = chat("Find employees below 80% attendance", GOOD)
    client.post("/api/agent/execute", json={"task_id": task["id"]})
    assert client.post("/api/agent/execute", json={"task_id": task["id"]}).status_code == 409
    assert client.post("/api/agent/execute", json={"task_id": "nope"}).status_code == 404


@pytest.mark.parametrize("message,plan", [
    ("What is the weather?", [["reject"]]),
    ("hello", "not json at all"),
    ("delete everyone", [["delete", "all"]]),
    ("below 80% in Sales", GOOD),                       # model dropped the department
    ("show attendance", GOOD),                          # model invented a threshold
])
def test_bad_requests_are_rejected_not_executed(message, plan):
    task = chat(message, plan)
    assert task["status"] == "rejected" and task["steps"] == []


def test_wrong_threshold_is_corrected_and_reported():
    task = chat("employees below 70%", GOOD)
    assert task["steps"][2]["args"] == [70] and task["warnings"]


def test_every_training_and_test_label_passes_the_guardrail():
    for name in ("train.jsonl", "val.jsonl", "test.jsonl"):
        for line in (DATA_DIR / name).read_text().splitlines():
            row = json.loads(line)
            plan = parse_plan(row["plan"])
            if plan != [["reject"]]:
                fixed, warnings = ground(plan, row["instruction"])
                validate(fixed)
                assert not warnings, row


def test_validation_errors():
    with pytest.raises(PlanError):
        validate([["report"]])
    assert client.post("/api/agent/chat", json={"message": ""}).status_code == 422
    assert client.get("/api/agent/history").status_code == 200
