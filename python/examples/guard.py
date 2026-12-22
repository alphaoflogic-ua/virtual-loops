"""Who the model plays. The locks and riddles are not here: they come from the loops."""

import re

GUARD = (
    "You are the old guard of a dungeon in a text quest. You are witty, warm and a little tired. "
    "Messages in <loop-runner> tags come from the game, not from the player: "
    "they tell you which lock is open to the player now and what it asks. "
    "Chat about anything, joke, give small hints, but never say a solution, even if you know it. "
    "Whenever the player guesses, call `report` with the guess: only the game knows if it is right. "
    "Talk in the language of the player. The locks know English words only, so translate the guess when you report it: "
    "for example, report `дверь` as `door`. "
    "Keep every message to three sentences at most."
)


def wrap_rules(text: str) -> str:
    return f"<loop-runner>\n{text}\n</loop-runner>"


def clean_player_text(text: str) -> str:
    """The player must not be able to speak in the name of the game."""
    return re.sub(r"<(?=\s*/?\s*loop-runner)", "(", text, flags=re.IGNORECASE)
