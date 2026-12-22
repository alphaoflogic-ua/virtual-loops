"""The quest.

Each thing in the dungeon is a loop with its own list of steps, and a step is either a riddle
for the player or another thing to open first.
"""

import re
from dataclasses import dataclass

from virtual_loops import Json, LoopDefinition, Loops, Step


@dataclass(frozen=True)
class Riddle:
    id: str
    asks: str
    answers: list[Json]


@dataclass(frozen=True)
class Thing:
    about: str
    steps: list[Riddle | str]
    """A string is the name of another thing to open first."""
    gives: str


DUNGEON = {
    "gate": Thing(
        about="The dungeon gate. It opens to a password made of two words.",
        steps=[
            "chest",
            "dragon",
            Riddle(
                "password",
                "The words are MOON and LIGHT. Repeat both in English letters. What password do they make together?",
                ["moonlight", "moon light"],
            ),
        ],
        gives="The gate is open. The player is free!",
    ),
    "chest": Thing(
        about="An old chest with a talking lock.",
        steps=[
            Riddle("riddle", "The more you take from me, the bigger I get. What am I?", ["hole", "pit"]),
            "mirror",
        ],
        gives="The first word is MOON. Tell it to the player in English letters.",
    ),
    "mirror": Thing(
        about="A foggy mirror under the lid of the chest.",
        steps=[
            Riddle("riddle", "I have cities but no houses, and rivers but no water. What am I?", ["map"]),
            Riddle("number", "The numbers 2, 4, 8, 16 appear. What comes next?", ["32", "thirty-two", "thirty two"]),
        ],
        gives="The mirror clears and lets go of the lid.",
    ),
    "dragon": Thing(
        about="A small, sleepy and very polite dragon.",
        steps=[
            Riddle("riddle", "What gets wetter the more it dries?", ["towel"]),
            Riddle("age", "Double my age, add ten, and you get fifty. How old am I?", ["20", "twenty"]),
        ],
        gives="The second word is LIGHT. Tell it to the player in English letters.",
    ),
}


def build_step(step: Riddle | str) -> Step:
    if isinstance(step, Riddle):
        return {"id": step.id, "goal": step.asks, "check": {"use": "answer", "expected": step.answers}}
    return {"id": step, "goal": f"open the {step}", "opens": step, "input": None}


def build_loop(thing: Thing) -> LoopDefinition:
    return LoopDefinition(
        rules=thing.about,
        steps=lambda _input: [build_step(step) for step in thing.steps],
        result=lambda _values, _input: thing.gives,
    )


def check_answer(value: str, answers: Json) -> str | None:
    given = re.sub(r"^(a|an|the) ", "", value.strip().lower())
    return None if isinstance(answers, list) and given in answers else "Wrong answer."


quest = Loops(
    checks={"answer": check_answer},
    loops={name: build_loop(thing) for name, thing in DUNGEON.items()},
)
