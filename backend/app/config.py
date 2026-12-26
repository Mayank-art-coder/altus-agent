"""Paths and settings shared by training and serving."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
MODEL_DIR = ROOT / "model"
MODEL_PATH = Path(os.getenv("MODEL_PATH", MODEL_DIR / "planner.pt"))
REPORT_DIR = ROOT / "reports"
DB_PATH = Path(os.getenv("DB_PATH", ROOT / "history.db"))
MODEL_NAME = "tiny transformer encoder (trained locally from scratch)"

DEPARTMENTS = ["Engineering", "Sales", "Marketing", "HR", "Finance", "Operations"]
MONTHS = {"september": "2026-09", "october": "2026-10", "november": "2026-11"}
