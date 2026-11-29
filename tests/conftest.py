import datetime as dt

import pytest

from app.dialogue.manager import DialogueManager

TODAY = dt.date(2026, 12, 1)   # a Tuesday; fixed so every test run sees the same schedule


@pytest.fixture()
def dm(tmp_path):
    """A fresh assistant with its own empty database and a frozen clock."""
    return DialogueManager(db_path=str(tmp_path / "test.db"), clock=lambda: TODAY)


def say(dm, session, *messages):
    """Send several user turns and return the last reply."""
    reply = None
    for m in messages:
        reply = dm.handle(session, m)
    return reply
