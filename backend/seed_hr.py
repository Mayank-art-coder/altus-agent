"""Adds synthetic leave records, sharp November drops and perfect attendance. Safe to re-run."""
import pandas as pd
from app.config import DATA_DIR

a = pd.read_csv(DATA_DIR / "attendance.csv")
nov = a.date.str.startswith("2026-11")
for e in ["E002", "E014", "E033"]:
    idx = a[nov & (a.employee_id == e)].index
    a.loc[idx, "status"] = ["Absent" if i % 3 == 0 else "Present" for i in range(len(idx))]
a.loc[a.employee_id.isin(["E005", "E021"]), "status"] = "Present"
a.to_csv(DATA_DIR / "attendance.csv", index=False)
pd.DataFrame([["E002", "Medical", "2026-11-02", "2026-11-06", "Approved"],
              ["E008", "Parental", "2026-10-05", "2026-10-16", "Approved"],
              ["E014", "Casual", "2026-11-09", "2026-11-10", "Approved"],
              ["E020", "Medical", "2026-09-14", "2026-09-18", "Pending"]],
             columns=["employee_id", "type", "from", "to", "status"]).to_csv(DATA_DIR / "leave.csv", index=False)
