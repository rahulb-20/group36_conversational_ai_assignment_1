"""Replay the scripted scenarios and write the conversation transcripts used in the report.

    python -m scripts.run_transcripts            # writes docs/transcripts/*.md

The clock is frozen at 2026-12-01 and a fresh in-memory database is used for each scenario,
so the output is identical on every machine.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from app.dialogue.manager import DialogueManager
from scripts.scenarios import SCENARIOS

TODAY = dt.date(2026, 12, 1)
OUT = Path(__file__).resolve().parent.parent / "docs" / "transcripts"


def run(scenario: dict):
    dm = DialogueManager(db_path=":memory:", clock=lambda: TODAY)
    lines, reply = [], None
    for text in scenario["turns"]:
        reply = dm.handle(scenario["id"], text)
        lines.append("**User:** %s\n" % (text if text else "*(empty message)*"))
        lines.append("> `intent=%s (%.2f)` `stage=%s` `%s`\n" % (reply.intent, reply.confidence, reply.stage,
                                                              " > ".join(reply.trace) or "-"))
        lines.append("**Assistant:**\n```\n%s\n```\n" % reply.text)
    return lines, scenario["check"](reply, dm)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    failures = 0
    for sc in SCENARIOS:
        lines, ok = run(sc)
        failures += not ok
        header = "# %s - %s\n\nClock frozen at %s. Success criterion met: **%s**\n\n" % (
            sc["id"], sc["title"], TODAY, "PASS" if ok else "FAIL")
        (OUT / ("%s.md" % sc["id"])).write_text(header + "\n".join(lines), encoding="utf-8")
        print("%s  %-4s %s" % ("PASS" if ok else "FAIL", sc["id"], sc["title"]))
    if failures:                       # non-zero exit so CI fails when a scenario regresses
        raise SystemExit("%d scenario(s) failed" % failures)


if __name__ == "__main__":
    main()
