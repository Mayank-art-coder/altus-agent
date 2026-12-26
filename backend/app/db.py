"""Task history in SQLite, so it survives a server restart."""
import json
import sqlite3
from contextlib import closing

from app.config import DB_PATH


def _connect():
    con = sqlite3.connect(DB_PATH)
    con.execute("CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, created TEXT, body TEXT)")
    return con


def save(task: dict) -> None:
    with closing(_connect()) as con, con:
        con.execute("INSERT OR REPLACE INTO tasks VALUES (?,?,?)", (task["id"], task["created"], json.dumps(task)))


def get(task_id: str):
    with closing(_connect()) as con:
        row = con.execute("SELECT body FROM tasks WHERE id=?", (task_id,)).fetchone()
    return json.loads(row[0]) if row else None


def history(limit: int = 20) -> list:
    with closing(_connect()) as con:
        rows = con.execute("SELECT body FROM tasks ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
    return [json.loads(r[0]) for r in rows]
