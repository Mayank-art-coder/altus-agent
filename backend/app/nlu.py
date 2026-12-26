"""The model: a small transformer encoder with one classification head per decision.

The model reads the sentence and decides WHAT to do. Numbers, department and month
are slot values, copied from the user's text by code.
"""
import re

import torch
from torch import nn

from app.config import DEPARTMENTS, MONTHS

HEADS = {
    "intent": ["attendance", "dept_summary", "directory", "headcount", "reject"],
    "compare": ["none", "below", "at_most", "above", "at_least"],
    "sort": ["none", "asc", "desc"],
    "limit": ["no", "yes"],
    "group": ["no", "yes"],
}
MAX_LEN = 48
PAD, UNK, CLS = 0, 1, 2
DEPT_WORDS = {d.lower() for d in DEPARTMENTS}


def tokenize(text: str) -> list:
    """Words, with values replaced by placeholders so 'below 63% in HR' looks like 'below 80% in Sales'."""
    out = []
    for w in re.findall(r"[a-z]+|\d+(?:\.\d+)?|%|[?,]", text.lower()):
        if w[0].isdigit():
            w = "<num>"
        elif w in DEPT_WORDS:
            w = "<dept>"
        elif w in MONTHS:
            w = "<month>"
        elif w == "%":
            w = "percent"
        out.append(w)
    return out


def encode(text: str, vocab: dict) -> list:
    return [CLS] + [vocab.get(w, UNK) for w in tokenize(text)][: MAX_LEN - 1]


class PlannerNet(nn.Module):
    def __init__(self, vocab_size: int, dim: int = 128):
        super().__init__()
        self.words = nn.Embedding(vocab_size, dim, padding_idx=PAD)
        self.positions = nn.Embedding(MAX_LEN, dim)
        layer = nn.TransformerEncoderLayer(dim, nhead=4, dim_feedforward=256, dropout=0.1,
                                           batch_first=True, activation="gelu")
        self.encoder = nn.TransformerEncoder(layer, num_layers=2, enable_nested_tensor=False)
        self.heads = nn.ModuleDict({k: nn.Linear(dim, len(v)) for k, v in HEADS.items()})

    def forward(self, ids):
        x = self.words(ids) + self.positions(torch.arange(ids.shape[1]))
        x = self.encoder(x, src_key_padding_mask=ids.eq(PAD))
        return {k: head(x[:, 0]) for k, head in self.heads.items()}


def labels_from_plan(plan: list) -> dict:
    steps = {s[0]: s[1:] for s in plan}
    compare = next((c for c in HEADS["compare"] if c in steps), "none")
    if "reject" in steps:
        intent = "reject"
    elif steps["load"] == ["employees"]:
        intent = "headcount" if "by_department" in steps else "directory"
    else:
        plain = not ({"department", "limit", "sort"} & set(steps)) and compare == "none"
        intent = "dept_summary" if "by_department" in steps and plain else "attendance"
    return {"intent": intent, "compare": compare, "sort": steps.get("sort", ["none"])[0],
            "limit": "yes" if "limit" in steps else "no",
            "group": "yes" if "by_department" in steps else "no"}


def build_plan(choice: dict, text: str) -> list:
    """Turns the model's decisions plus the values in the text into a list of operations."""
    intent = choice["intent"]
    if intent == "reject":
        return [["reject"]]
    low = text.lower()
    dept = next((d for d in DEPARTMENTS if re.search(rf"\b{d.lower()}\b", low)), None)
    month = next((code for name, code in MONTHS.items() if name in low), None)
    if intent in ("directory", "headcount"):
        plan = [["load", "employees"]]
        if dept:
            plan.append(["department", dept])
        if intent == "headcount":
            plan.append(["by_department"])
        return plan + [["report"]]

    plan = [["load", "attendance"]]
    if month:
        plan.append(["month", month])
    plan.append(["attendance_rate"])
    if dept:
        plan.append(["department", dept])

    percent = re.search(r"(\d+)\s*(?:%|percent)", low)
    numbers = re.findall(r"\d+", low)
    if percent:
        numbers.remove(percent.group(1))
    if choice["compare"] != "none":
        value = percent.group(1) if percent else (numbers.pop(0) if numbers else -1)
        plan.append([choice["compare"], int(value)])  # -1 makes the guardrail ask for a number
    if choice["sort"] != "none":
        plan.append(["sort", choice["sort"]])
    if choice["limit"] == "yes":
        plan.append(["limit", int(numbers[0]) if numbers else 0])
    if choice["group"] == "yes" or intent == "dept_summary":
        plan.append(["by_department"])
    return plan + [["report"]]
