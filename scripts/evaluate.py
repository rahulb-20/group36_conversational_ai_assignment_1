"""Reproducible evaluation of every layer of the assistant.

    python -m scripts.evaluate

Metrics (justification in the report, section 6):
  1. Intent classification  - accuracy and macro-F1, 5-fold stratified CV + separate held-out set
  2. Entity extraction      - per-slot accuracy and exact-match rate per utterance
  3. FAQ retrieval          - top-1 accuracy and correct rejection of unanswerable questions
  4. Dialogue level         - task success rate and turns per scenario on scripted conversations
  5. Latency                - per-turn response time (mean / p50 / p95) over repeated runs
Results are written to docs/evaluation_results.md and .json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import sklearn
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import StratifiedKFold

from app import config
from app.dialogue.manager import DialogueManager
from app.nlu.entities import EntityExtractor
from app.nlu.intent_classifier import IntentClassifier, load_training_data
from app.services.faq import FaqRetriever
from scripts.scenarios import SCENARIOS

TODAY = dt.date(2026, 12, 1)
DOCS = Path(__file__).resolve().parent.parent / "docs"
FAQ_TESTS = [("what do I need to carry for the visit", "FAQ-01"), ("how early do I have to reach", "FAQ-02"),
             ("for how many months is a referral valid", "FAQ-03"), ("my referral expired what now", "FAQ-04"),
             ("what is the cancellation policy", "FAQ-05"), ("where can I park my car", "FAQ-06"),
             ("are you open on sunday", "FAQ-07"), ("can I get an appointment today itself", "FAQ-08"),
             ("what is the consultation fee", "FAQ-09"), ("is a referral mandatory", "FAQ-10"),
             ("is there wheelchair access", "FAQ-11"), ("which departments do you have", "FAQ-12"),
             ("I lost my referral code", "FAQ-13"),
             ("tell me a joke", None), ("who won the match yesterday", None), ("what is the capital of france", None)]


def eval_intents(seed: int) -> dict:
    texts, labels = load_training_data()
    texts, labels = np.array(texts), np.array(labels)
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    acc, f1 = [], []
    for train, test in folds.split(texts, labels):
        clf = IntentClassifier(seed).fit(list(texts[train]), list(labels[train]))
        pred = [clf.predict_model(t).label for t in texts[test]]
        acc.append(accuracy_score(labels[test], pred))
        f1.append(f1_score(labels[test], pred, average="macro"))

    t0 = time.perf_counter()
    clf = IntentClassifier(seed).fit()
    train_seconds = time.perf_counter() - t0
    held = json.loads((config.DATA_DIR / "intent_test.json").read_text(encoding="utf-8"))["items"]
    gold = [g for _, g in held]
    model_pred = [clf.predict_model(t).label for t, _ in held]
    full_pred = [clf.predict(t).label for t, _ in held]          # rule layer + model, as deployed
    confs = [clf.predict_model(t).confidence for t, _ in held]
    errors = [{"text": t, "gold": g, "pred": p} for (t, g), p in zip(held, full_pred) if g != p]
    return {
        "train_examples": int(len(texts)), "classes": int(len(set(labels))),
        "cv_accuracy_mean": float(np.mean(acc)), "cv_accuracy_std": float(np.std(acc)),
        "cv_macro_f1_mean": float(np.mean(f1)), "cv_macro_f1_std": float(np.std(f1)),
        "heldout_n": len(held),
        "heldout_accuracy_model": accuracy_score(gold, model_pred),
        "heldout_macro_f1_model": f1_score(gold, model_pred, average="macro"),
        "heldout_accuracy_pipeline": accuracy_score(gold, full_pred),
        "heldout_macro_f1_pipeline": f1_score(gold, full_pred, average="macro"),
        "heldout_below_threshold": int(sum(c < config.INTENT_THRESHOLD for c in confs)),
        "train_seconds": train_seconds,
        "per_class": classification_report(gold, full_pred, output_dict=True, zero_division=0),
        "errors": errors,
    }


def eval_entities() -> dict:
    ex = EntityExtractor()
    items = json.loads((config.DATA_DIR / "entity_test.json").read_text(encoding="utf-8"))["items"]
    exact, slot_total, slot_ok, errors = 0, 0, 0, []
    for it in items:
        got = ex.extract(it["text"], TODAY)
        flat = {k: (("flexible" if v["flexible"] else v["start"]) if k == "date" else v) for k, v in got.items()}
        for k, v in it["expect"].items():
            slot_total += 1
            slot_ok += flat.get(k) == v
        if flat == it["expect"]:
            exact += 1
        else:
            errors.append({"text": it["text"], "expected": it["expect"], "got": flat})
    return {"n": len(items), "exact_match": exact / len(items), "slot_accuracy": slot_ok / slot_total,
            "slots_scored": slot_total, "errors": errors}


def eval_faq() -> dict:
    faq = FaqRetriever()
    ok, errors = 0, []
    for q, gold in FAQ_TESTS:
        entry, score = faq.search(q)
        got = entry["id"] if entry else None
        ok += got == gold
        if got != gold:
            errors.append({"query": q, "gold": gold, "got": got, "score": round(score, 3)})
    return {"n": len(FAQ_TESTS), "top1_accuracy": ok / len(FAQ_TESTS), "errors": errors}


def eval_dialogues(repeats: int) -> dict:
    rows, latencies = [], []
    for rep in range(repeats):
        for sc in SCENARIOS:
            dm = DialogueManager(db_path=":memory:", clock=lambda: TODAY)
            reply = None
            for text in sc["turns"]:
                t0 = time.perf_counter()
                reply = dm.handle(sc["id"], text)
                latencies.append((time.perf_counter() - t0) * 1000)
            if rep == 0:
                rows.append({"id": sc["id"], "title": sc["title"], "turns": len(sc["turns"]),
                             "success": bool(sc["check"](reply, dm))})
    lat = sorted(latencies)
    return {"scenarios": rows, "task_success_rate": sum(r["success"] for r in rows) / len(rows),
            "mean_turns": statistics.mean(r["turns"] for r in rows),
            "latency_ms": {"n": len(lat), "repeats": repeats, "mean": statistics.mean(lat),
                           "p50": lat[len(lat) // 2], "p95": lat[int(len(lat) * 0.95) - 1], "max": lat[-1]}}


def to_markdown(res: dict) -> str:
    i, e, f, d = res["intent"], res["entities"], res["faq"], res["dialogue"]
    L = d["latency_ms"]
    md = ["# Evaluation results", "",
          "Generated by `python -m scripts.evaluate`. Clock frozen at %s, seed %d." % (TODAY, config.SEED), "",
          "**Environment:** Python %s, scikit-learn %s, numpy %s, %s." % (
              res["env"]["python"], res["env"]["sklearn"], res["env"]["numpy"], res["env"]["platform"]), "",
          "## 1. Intent classification", "",
          "| Measure | Value |", "|---|---|",
          "| Training utterances / classes | %d / %d |" % (i["train_examples"], i["classes"]),
          "| 5-fold CV accuracy (mean +/- std) | %.3f +/- %.3f |" % (i["cv_accuracy_mean"], i["cv_accuracy_std"]),
          "| 5-fold CV macro-F1 (mean +/- std) | %.3f +/- %.3f |" % (i["cv_macro_f1_mean"], i["cv_macro_f1_std"]),
          "| Held-out utterances | %d |" % i["heldout_n"],
          "| Held-out accuracy, model only | %.3f |" % i["heldout_accuracy_model"],
          "| Held-out macro-F1, model only | %.3f |" % i["heldout_macro_f1_model"],
          "| Held-out accuracy, rules + model (deployed) | %.3f |" % i["heldout_accuracy_pipeline"],
          "| Held-out macro-F1, rules + model (deployed) | %.3f |" % i["heldout_macro_f1_pipeline"],
          "| Held-out utterances below confidence threshold %.2f | %d |" % (config.INTENT_THRESHOLD,
                                                                          i["heldout_below_threshold"]),
          "| Training time | %.2f s |" % i["train_seconds"], "",
          "Per-class F1 on the held-out set (deployed pipeline):", "", "| Intent | Precision | Recall | F1 | n |",
          "|---|---|---|---|---|"]
    for name, row in i["per_class"].items():
        if isinstance(row, dict) and name not in ("macro avg", "weighted avg"):
            md.append("| %s | %.2f | %.2f | %.2f | %d |" % (name, row["precision"], row["recall"], row["f1-score"],
                                                           row["support"]))
    md += ["", "Misclassified held-out utterances:", ""]
    md += ["- \"%s\" - gold `%s`, predicted `%s`" % (x["text"], x["gold"], x["pred"]) for x in i["errors"]] or ["- none"]
    md += ["", "## 2. Entity extraction", "", "| Measure | Value |", "|---|---|",
           "| Labelled utterances | %d |" % e["n"],
           "| Slot accuracy (%d slots) | %.3f |" % (e["slots_scored"], e["slot_accuracy"]),
           "| Exact match per utterance | %.3f |" % e["exact_match"], ""]
    md += ["- miss: \"%s\" expected %s got %s" % (x["text"], x["expected"], x["got"]) for x in e["errors"]]
    md += ["", "## 3. FAQ retrieval", "", "| Measure | Value |", "|---|---|",
           "| Queries (13 answerable + 3 unanswerable) | %d |" % f["n"],
           "| Top-1 accuracy incl. correct rejection | %.3f |" % f["top1_accuracy"], ""]
    md += ["- miss: \"%s\" gold %s got %s (score %.2f)" % (x["query"], x["gold"], x["got"], x["score"])
           for x in f["errors"]]
    md += ["", "## 4. Dialogue-level task success", "", "| Scenario | Turns | Success criterion met |", "|---|---|---|"]
    md += ["| %s - %s | %d | %s |" % (r["id"], r["title"], r["turns"], "yes" if r["success"] else "NO")
           for r in d["scenarios"]]
    md += ["", "Task success rate: **%.0f%%** (%d scenarios); mean turns per scenario: %.1f."
           % (100 * d["task_success_rate"], len(d["scenarios"]), d["mean_turns"]), "",
           "## 5. Latency per turn", "",
           "%d turns measured (%d repeats of all scenarios, in-process, in-memory SQLite)." % (L["n"], L["repeats"]),
           "", "| mean | p50 | p95 | max |", "|---|---|---|---|",
           "| %.2f ms | %.2f ms | %.2f ms | %.2f ms |" % (L["mean"], L["p50"], L["p95"], L["max"]), ""]
    return "\n".join(md)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=5, help="repetitions for the latency measurement")
    args = parser.parse_args()
    res = {"env": {"python": sys.version.split()[0], "sklearn": sklearn.__version__, "numpy": np.__version__,
                   "platform": platform.platform()},
           "intent": eval_intents(config.SEED), "entities": eval_entities(), "faq": eval_faq(),
           "dialogue": eval_dialogues(args.repeats)}
    DOCS.mkdir(exist_ok=True)
    (DOCS / "evaluation_results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    md = to_markdown(res)
    (DOCS / "evaluation_results.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
