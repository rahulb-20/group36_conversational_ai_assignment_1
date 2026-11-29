"""Fail the build when the measurable objectives from the report are not met.

    python -m scripts.evaluate && python -m scripts.quality_gate

Reads docs/evaluation_results.json. Latency is checked loosely because shared CI
machines are noisy.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RESULTS = Path(__file__).resolve().parent.parent / "docs" / "evaluation_results.json"


def main() -> int:
    res = json.loads(RESULTS.read_text(encoding="utf-8"))
    gates = [
        ("O1 task success rate == 100%", res["dialogue"]["task_success_rate"], lambda v: v == 1.0),
        ("O2 held-out intent accuracy >= 0.90", res["intent"]["heldout_accuracy_pipeline"], lambda v: v >= 0.90),
        ("O3 slot accuracy >= 0.95", res["entities"]["slot_accuracy"], lambda v: v >= 0.95),
        ("O4 median latency < 100 ms", res["dialogue"]["latency_ms"]["p50"], lambda v: v < 100),
        ("FAQ top-1 accuracy >= 0.90", res["faq"]["top1_accuracy"], lambda v: v >= 0.90),
    ]
    failed = 0
    for name, value, ok in gates:
        passed = ok(value)
        failed += not passed
        print("%s  %-38s %.3f" % ("PASS" if passed else "FAIL", name, value))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
