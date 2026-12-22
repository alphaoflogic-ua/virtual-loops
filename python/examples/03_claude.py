"""The same runbook with a real model. You are the engineer: ask questions, argue, report readings."""

import os

from virtual_loops import Session, run_turn

from .claude import create_claude
from .runbook import runbook

model = create_claude(os.environ.get("MODEL", "claude-opus-5-6"))
session = Session(runbook.start("verify", "checkout").state)
done = False
print("Checkout is failing. Say something (Ctrl+C to leave).")

while not done:
    text = input("\n> ")
    if not text.strip():
        continue
    turn = run_turn(
        runbook,
        model,
        session,
        text,
        on_event=lambda event: print(f"  [{event.type} {event.path}]"),
    )
    done = turn.done
    print(f"\n{turn.reply}")
