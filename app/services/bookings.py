"""SQLite-backed mock booking service. Nothing leaves the local machine."""
from __future__ import annotations

import sqlite3
import threading
from typing import List, Optional

from app import config

_SCHEMA = """
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    referral_code TEXT NOT NULL,
    slot_id TEXT NOT NULL,
    doctor TEXT, specialty TEXT, location TEXT, date TEXT, time TEXT,
    status TEXT NOT NULL DEFAULT 'confirmed'
);
"""


class BookingError(Exception):
    """Raised when a booking cannot be completed (slot taken, referral reused...)."""


class BookingStore:
    def __init__(self, db_path: str = config.DB_PATH):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.conn.executescript(_SCHEMA)
            self.conn.commit()

    @staticmethod
    def _public_id(row_id: int) -> str:
        return "APT-%04d" % (1000 + row_id)

    @staticmethod
    def _row_id(booking_id: str) -> int:
        return int(booking_id.split("-")[1]) - 1000

    def taken_slot_ids(self) -> set:
        with self.lock:
            rows = self.conn.execute("SELECT slot_id FROM bookings WHERE status='confirmed'").fetchall()
        return {r["slot_id"] for r in rows}

    def active_for_referral(self, code: str) -> Optional[str]:
        with self.lock:
            row = self.conn.execute(
                "SELECT id FROM bookings WHERE referral_code=? AND status='confirmed'", (code,)).fetchone()
        return self._public_id(row["id"]) if row else None

    def create(self, session_id: str, referral_code: str, slot: dict) -> str:
        with self.lock:   # check-and-insert is atomic so two sessions cannot take one slot
            clash = self.conn.execute(
                "SELECT 1 FROM bookings WHERE slot_id=? AND status='confirmed'", (slot["slot_id"],)).fetchone()
            if clash:
                raise BookingError("slot_taken")
            used = self.conn.execute(
                "SELECT 1 FROM bookings WHERE referral_code=? AND status='confirmed'", (referral_code,)).fetchone()
            if used:
                raise BookingError("referral_used")
            cur = self.conn.execute(
                "INSERT INTO bookings (session_id, referral_code, slot_id, doctor, specialty, location, date, time)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (session_id, referral_code, slot["slot_id"], slot["doctor"], slot["specialty"],
                 slot["location"], slot["date"], slot["time"]))
            self.conn.commit()
            return self._public_id(cur.lastrowid)

    def get(self, booking_id: str) -> Optional[dict]:
        with self.lock:
            row = self.conn.execute("SELECT * FROM bookings WHERE id=?", (self._row_id(booking_id),)).fetchone()
        return dict(row) if row else None

    def cancel(self, booking_id: str) -> bool:
        with self.lock:
            cur = self.conn.execute(
                "UPDATE bookings SET status='cancelled' WHERE id=? AND status='confirmed'",
                (self._row_id(booking_id),))
            self.conn.commit()
            return cur.rowcount == 1

    def all(self) -> List[dict]:
        with self.lock:
            return [dict(r) for r in self.conn.execute("SELECT * FROM bookings ORDER BY id").fetchall()]
