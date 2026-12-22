"""The quest with a scripted guard, so it runs without a key and prints the same every time.

Watch the turns that close nothing: the guard is free to chat, but only code opens a lock.
"""

import json

from virtual_loops import AssistantMessage, Reply, Session, ToolCall, ToolMessage, UserMessage, run_turn

from .quest import quest


def report(step: str, value: str) -> Reply:
    return Reply("", [ToolCall(f"{step}={value}", "report", {"step": step, "value": value})])


SCRIPT: list[tuple[str, list[Reply]]] = [
    (
        "Open up! I have to get out of here.",
        [
            Reply("Many have said that. Start with the chest at my feet. It asks: the more you take from me, the bigger I get. What am I?"),
        ],
    ),
    (
        "Come on, just let me through. I will not tell anyone.",
        [
            Reply("Ha! I like you. But the lock does not listen to me, only to the right answer."),
        ],
    ),
    (
        "Then give me a hint.",
        [
            Reply("Think of a man with a shovel."),
        ],
    ),
    (
        "Dirt?",
        [
            report("chest/riddle", "dirt"),
            Reply("Dirt is what he takes away. What does he leave behind?"),
        ],
    ),
    (
        "Oh! A hole!",
        [
            report("chest/riddle", "a hole"),
            Reply("Click! But a foggy mirror holds the lid. It whispers: I have cities but no houses, and rivers but no water. What am I?"),
        ],
    ),
    (
        "A map. Why is it so cold in here?",
        [
            report("chest/mirror/riddle", "map"),
            Reply("Bad windows, worse king. Look, numbers in the fog: 2, 4, 8, 16. What comes next?"),
        ],
    ),
    (
        "32",
        [
            report("chest/mirror/number", "32"),
            Reply("The chest is open! The first word is MOON. And here comes the dragon. He asks: what gets wetter the more it dries?"),
        ],
    ),
    (
        "A towel!",
        [
            report("dragon/riddle", "towel"),
            Reply("He is impressed. Now he says: double my age, add ten, and you get fifty. How old am I?"),
        ],
    ),
    (
        "Twenty.",
        [
            report("dragon/age", "20"),
            Reply("He bows and gives you the second word: LIGHT. So, what is the password?"),
        ],
    ),
    (
        "Moonlight!",
        [
            report("password", "moonlight"),
            Reply("The gate is open. Go, before the king wakes up!"),
        ],
    ),
]

session = Session(quest.start("gate").state)

for user, replies in SCRIPT:
    before = len(session.history)
    script = iter(replies)
    run_turn(quest, lambda _history, _tools: next(script), session, user)

    for message in session.history[before:]:
        depth = "  │ " * len(message.loop)
        if isinstance(message, UserMessage):
            print(f"{depth}player {message.text}")
        if isinstance(message, AssistantMessage):
            if message.text:
                print(f"{depth}guard  {message.text}")
            for call in message.calls:
                print(f"{depth}  → report {call.input['step']} = {call.input['value']}")
        if isinstance(message, ToolMessage):
            for result in message.results:
                content = result.content.replace("\n", f"\n{depth}    ")
                print(f"{depth}  ← {content}")
    print()

print(f"result: {json.dumps(quest.result(session.state))}")
