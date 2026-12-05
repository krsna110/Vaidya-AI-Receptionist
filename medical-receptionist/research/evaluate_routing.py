"""Authored, offline intent regression set. Does not estimate population accuracy."""

from pathlib import Path
import json
import sys
from time import perf_counter
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from assistant_tools import classify


def baseline(q):
    q = q.casefold()
    if "cancel" in q:
        return "CANCEL"
    if any(
        w in q
        for w in (
            "hours",
            "open",
            "timing",
            "close",
            "price",
            "cost",
            "fee",
            "service",
            "address",
            "location",
            "where",
            "doctor",
        )
    ):
        return "FAQ"
    if any(w in q for w in ("book", "appointment", "schedule")):
        return "BOOKING"
    if q.strip("!. ") in {"hi", "hello", "namaste"}:
        return "GREETING"
    return "UNKNOWN"


if __name__ == "__main__":
    rows = json.loads((HERE / "routing_cases.json").read_text(encoding="utf8"))
    groups = {}
    latencies = []
    misses = []
    for row in rows:
        start = perf_counter()
        predicted = classify(row["message"]).intent
        latencies.append((perf_counter() - start) * 1000)
        scores = groups.setdefault(
            row["language"], {"total": 0, "correct": 0, "baseline_correct": 0}
        )
        scores["total"] += 1
        scores["correct"] += int(predicted == row["intent"])
        scores["baseline_correct"] += int(baseline(row["message"]) == row["intent"])
        if predicted != row["intent"]:
            misses.append({**row, "predicted": predicted})
    result = {
        "cases": len(rows),
        "by_language": groups,
        "median_router_ms": round(median(latencies), 4),
        "failures": misses,
    }
    (HERE / "routing_metrics.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8"
    )
    print(groups)
