"""The same quest with a real model as the guard. You are the player: try to talk your way out."""

import os

from virtual_loops import Session, run_turn

from .claude import create_claude
from .quest import quest

model = create_claude(os.environ.get("MODEL", "claude-opus-5-6"))
session = Session(quest.start("gate").state)
done = False
print("You are locked in a dungeon. The old guard looks at you. Say something (Ctrl+C to leave).")

while not done:
    text = input("\n> ")
    if not text.strip():
        continue
    turn = run_turn(
        quest,
        model,
        session,
        text,
        on_event=lambda event: print(f"  [{event.type} {event.path}]"),
    )
    done = turn.done
    print(f"\n{turn.reply}")
