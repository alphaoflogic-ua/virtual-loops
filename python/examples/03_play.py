"""The same quest with a real model as the guard. You are the player: try to talk your way out."""

import os
import unicodedata
from pathlib import Path

from virtual_loops import Model, Session, run_turn

from .quest import quest



def to_plain_text(text: str) -> str:
    """A model's text could otherwise carry escape codes that drive the terminal."""
    return "".join(char for char in text if char in "\n\t" or unicodedata.category(char) != "Cc")


def load_env(path: Path) -> None:
    for line in path.read_text().splitlines() if path.exists() else []:
        name, separator, value = line.partition("=")
        if separator and not name.startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def create_model() -> Model:
    model, base_url = os.environ.get("MODEL", ""), os.environ.get("BASE_URL")
    if base_url:
        from .openai_compatible import create_openai_compatible

        return create_openai_compatible(base_url, os.environ.get("API_KEY", ""), model)

    from .claude import create_claude

    return create_claude(model or "claude-opus-5-6")


load_env(Path(__file__).parents[2] / ".env")
model = create_model()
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
    print(f"\n{to_plain_text(turn.reply)}")
