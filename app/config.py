"""Central configuration. Everything is overridable through environment variables
(or a local .env file) so that runs are reproducible."""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader (KEY=VALUE lines). Existing env vars win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv(BASE_DIR / ".env")

SEED = 42
INTENT_THRESHOLD = float(os.getenv("INTENT_THRESHOLD", "0.30"))  # below this -> "unknown"
FAQ_THRESHOLD = float(os.getenv("FAQ_THRESHOLD", "0.20"))
DB_PATH = os.getenv("ASSISTANT_DB", str(BASE_DIR / "assistant.db"))
MAX_MESSAGE_CHARS = 400
MAX_REFERRAL_ATTEMPTS = 3
BOOKING_HORIZON_DAYS = 90     # cannot book further ahead than this
FLEXIBLE_WINDOW_DAYS = 14     # "earliest available" searches this many days


def today() -> dt.date:
    """Current date. Set ASSISTANT_TODAY=YYYY-MM-DD to freeze it for tests/demos."""
    fixed = os.getenv("ASSISTANT_TODAY")
    return dt.date.fromisoformat(fixed) if fixed else dt.date.today()
