"""Session persistence. State is serialised to JSON in SQLite after every turn,
so a conversation survives a server restart and the API can stay stateless."""
from __future__ import annotations

import json
import sqlite3
import threading
from typing import Optional

from app import config
from app.dialogue.state import DialogueState


class SessionStore:
    def __init__(self, db_path: str = config.DB_PATH):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.conn.execute("CREATE TABLE IF NOT EXISTS sessions ("
                              "session_id TEXT PRIMARY KEY, state TEXT NOT NULL, "
                              "updated TEXT DEFAULT CURRENT_TIMESTAMP)")
            self.conn.commit()

    def load(self, session_id: str) -> Optional[DialogueState]:
        with self.lock:
            row = self.conn.execute("SELECT state FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        return DialogueState.from_dict(json.loads(row[0])) if row else None

    def save(self, state: DialogueState) -> None:
        payload = json.dumps(state.to_dict())
        with self.lock:
            self.conn.execute(
                "INSERT INTO sessions (session_id, state) VALUES (?, ?) "
                "ON CONFLICT(session_id) DO UPDATE SET state=excluded.state, updated=CURRENT_TIMESTAMP",
                (state.session_id, payload))
            self.conn.commit()

    def delete(self, session_id: str) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM sessions WHERE session_id=?", (session_id,))
            self.conn.commit()
