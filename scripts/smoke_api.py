"""End-to-end smoke test against a running API (used by CI and CD).

    python scripts/smoke_api.py http://127.0.0.1:8000

Waits for /health, books an appointment over HTTP and checks the stored session.
Standard library only, so it can run on a machine without the project installed.
Needs a fresh database, because the referral it uses can be booked only once.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
import uuid


def call(url: str, payload=None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
    for _ in range(60):                                   # wait up to 60 s for start-up
        try:
            health = call(base + "/health")
            break
        except (urllib.error.URLError, ConnectionError, OSError):
            time.sleep(1)
    else:
        print("FAIL: %s/health did not answer within 60 s" % base)
        return 1
    print("health:", health)

    session = "smoke-" + uuid.uuid4().hex[:8]
    reply = {}
    for message in ["Book dermatology at Hilltop with REF-2026-0002", "earliest available", "1", "yes"]:
        reply = call(base + "/chat", {"session_id": session, "message": message})
        print("> %-48s stage=%s" % (message, reply["stage"]))
    stored = call(base + "/session/" + session)

    checks = {
        "health ok": health.get("status") == "ok",
        "booking confirmed": reply.get("stage") == "booked" and str(reply.get("booking_id", "")).startswith("APT-"),
        "specialty kept across turns": reply.get("slots", {}).get("specialty") == "dermatology",
        "session persisted": stored.get("booking_id") == reply.get("booking_id") and stored.get("turn") == 4,
    }
    for name, ok in checks.items():
        print("%s  %s" % ("PASS" if ok else "FAIL", name))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
