"""Terminal chat interface.

    python -m app.interfaces.cli --debug

--debug prints the NLU result and the policy trace for every turn, which is
useful when explaining the pipeline in the demo video.
"""
from __future__ import annotations

import argparse
import uuid

from app import config
from app.dialogue.manager import DialogueManager
from app.nlg import templates as T


def main() -> None:
    parser = argparse.ArgumentParser(description="Specialist referral scheduling assistant (CLI)")
    parser.add_argument("--session", default=None, help="session id (reuse one to resume a conversation)")
    parser.add_argument("--debug", action="store_true", help="show intent, entities and policy trace")
    parser.add_argument("--db", default=config.DB_PATH, help="SQLite file (use :memory: for a throwaway run)")
    args = parser.parse_args()

    session = args.session or "cli-" + uuid.uuid4().hex[:8]
    dm = DialogueManager(db_path=args.db)
    print("Session %s | today=%s | type 'quit' to exit" % (session, dm.clock()))
    print("Assistant: " + T.WELCOME + "\n           Say 'help' to see what I can do.")
    while True:
        try:
            text = input("You: ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if text.strip().lower() in ("quit", "exit"):
            break
        reply = dm.handle(session, text)
        if args.debug:
            print("   [nlu] intent=%s (%.2f) entities=%s" % (reply.intent, reply.confidence, reply.entities))
            print("   [dm ] %s | stage=%s" % (" > ".join(reply.trace) or "-", reply.stage))
        print("Assistant: " + reply.text.replace("\n", "\n           "))
        if reply.stage == "ended":
            break


if __name__ == "__main__":
    main()
