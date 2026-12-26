"""Measures exact-plan accuracy on the hand-written test set, before and after training."""
import json
import time

from app.config import DATA_DIR, MODEL_DIR
from app.planner import Planner
from app.verifier import PlanError, ground, parse_plan, validate


def score(planner, rows, show_errors):
    raw_ok = guarded_ok = wrong_but_ran = 0
    start = time.time()
    for row in rows:
        expected = json.loads(row["plan"])
        output = planner.generate(row["instruction"])
        try:
            plan = parse_plan(output)
        except PlanError:
            plan = None
        raw_ok += plan == expected
        try:
            final = plan
            if plan != [["reject"]]:
                final, _ = ground(plan, row["instruction"])
                validate(final)
        except (PlanError, TypeError):
            final = [["reject"]]  # blocked by the guardrail
        guarded_ok += final == expected
        wrong_but_ran += final is not None and final != expected and final != [["reject"]]
        if show_errors and final != expected:
            print(f"  MISS: {row['instruction']}\n        got {output[:150]}")
    n = len(rows)
    return {"model_exact": f"{raw_ok}/{n}", "with_guardrail": f"{guarded_ok}/{n}",
            "wrong_plan_would_run": wrong_but_ran, "avg_seconds": round((time.time() - start) / n, 2)}


def main():
    rows = [json.loads(l) for l in (DATA_DIR / "test.jsonl").read_text().splitlines()]
    results = {}
    for name, trained in [("untrained", False), ("trained", True)]:
        planner = Planner(trained=trained)
        planner.load()
        if not planner.ready:
            raise SystemExit(planner.error)
        print(f"\nEvaluating {name} ...")
        results[name] = score(planner, rows, show_errors=trained)
        print(results[name])
    (MODEL_DIR / "eval_results.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
