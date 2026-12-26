"""REST API. Run with: uvicorn app.main:app --port 8000"""
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import agent, db
from app.config import MODEL_NAME, REPORT_DIR
from app.planner import Planner

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
planner = Planner()
execute_lock = threading.Lock()


@asynccontextmanager
async def lifespan(_app):
    planner.load()
    yield


app = FastAPI(title="Local Employee Agent", lifespan=lifespan)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class ExecuteRequest(BaseModel):
    task_id: str


def require(task_id: str) -> dict:
    task = db.get(task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    return task


@app.post("/api/agent/chat")
def chat(req: ChatRequest):
    """Understand the instruction and return a plan. Nothing is executed yet."""
    if not req.message.strip():
        raise HTTPException(422, "Instruction is empty")
    if not planner.ready:
        raise HTTPException(503, planner.error or "Model is still loading")
    return agent.plan_task(req.message.strip(), planner)


@app.post("/api/agent/execute", status_code=202)
def execute(req: ExecuteRequest, background: BackgroundTasks):
    with execute_lock:
        task = require(req.task_id)
        if task["status"] != "planned":
            raise HTTPException(409, f"Task is {task['status']}, only planned tasks can run")
        task["status"] = "queued"
        db.save(task)
    background.add_task(agent.execute_task, task)
    return task


@app.get("/api/agent/status")
def status(task_id: str | None = None):
    if task_id:
        return require(task_id)
    return {"model_loaded": planner.ready, "model": MODEL_NAME,
            "error": planner.error, "inference": "local CPU"}


@app.get("/api/agent/history")
def history(limit: int = 20):
    return db.history(max(1, min(limit, 100)))


@app.get("/api/agent/report/{task_id}.{fmt}")
def download(task_id: str, fmt: str):
    require(task_id)
    path = REPORT_DIR / f"{task_id}.{fmt}"
    if fmt not in ("csv", "md") or not path.exists():
        raise HTTPException(404, "Report not found")
    return FileResponse(path, filename=f"report-{task_id}.{fmt}")


# ---- leave desk and warnings ----
from typing import Literal
from datetime import date, datetime
from app import desk


class Decision(BaseModel):
    status: Literal["Approved", "Denied"]


class Application(BaseModel):
    employee_id: str
    type: Literal["Casual", "Medical", "Parental"]
    start: date
    end: date
    reason: str = Field(min_length=3, max_length=300)


class Notice(BaseModel):
    employee_id: str
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)


@app.get("/api/agent/leaves")
def leaves():
    return desk.leave_list()


@app.post("/api/agent/leaves")
def new_leave(a: Application):
    if a.end < a.start:
        raise HTTPException(422, "End date is before start date")
    try:
        desk.apply(a.employee_id, a.type, a.start.isoformat(), a.end.isoformat(), a.reason)
    except KeyError:
        raise HTTPException(404, "Employee not found")
    return {"ok": True}


@app.post("/api/agent/leaves/{leave_id}")
def decide(leave_id: int, d: Decision):
    if not desk.decide(leave_id, d.status):
        raise HTTPException(409, "Application not found or already decided")
    return {"ok": True}


@app.get("/api/agent/draft")
def draft(employee_id: str, month: str | None = None):
    try:
        return desk.draft(employee_id, month)
    except KeyError:
        raise HTTPException(404, "Employee not found")


@app.get("/api/agent/notices")
def notices():
    return desk.query("SELECT * FROM notices ORDER BY id DESC")


@app.post("/api/agent/notices")
def send_notice(n: Notice):
    desk.query("INSERT INTO notices (employee_id,subject,body,sent) VALUES (?,?,?,?)",
               (n.employee_id, n.subject, n.body, datetime.now().isoformat(timespec="seconds")))
    return {"ok": True}
