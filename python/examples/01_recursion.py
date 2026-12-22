"""The bare mechanism, with no model at all: loops A > B > C, three levels deep."""

import json

from virtual_loops import Advanced, Json, LoopDefinition, Loops


def equals(value: str, expected: Json) -> str | None:
    return None if value == expected else "That is not the value."


loops = Loops(
    checks={"equals": equals},
    loops={
        "A": LoopDefinition(
            rules="Rules of A.",
            steps=lambda _input: [
                {"id": "a1", "goal": "the first value", "check": {"use": "equals", "expected": "1"}},
                {"id": "a2", "goal": "whatever B returns", "opens": "B", "input": None},
                {"id": "a3", "goal": "the last value", "check": {"use": "equals", "expected": "5"}},
            ],
        ),
        "B": LoopDefinition(
            rules="Rules of B.",
            steps=lambda _input: [
                {"id": "b1", "goal": "a value of B", "check": {"use": "equals", "expected": "2"}},
                {"id": "b2", "goal": "whatever C returns", "opens": "C", "input": None},
            ],
            result=lambda values, _input: f"B({values['b1']}, {values['b2']})",
        ),
        "C": LoopDefinition(
            rules="Rules of C.",
            steps=lambda _input: [
                {"id": "c1", "goal": "a value of C", "check": {"use": "equals", "expected": "3"}},
                {"id": "c2", "goal": "another value of C", "check": {"use": "equals", "expected": "4"}},
            ],
            result=lambda values, _input: f"C({values['c1']}, {values['c2']})",
        ),
    },
)


def show(now: Advanced) -> None:
    for event in now.events:
        what = event.value if event.type == "opened" else json.dumps(event.value)
        print(f"    {event.type} {event.path or '(root)'}: {what}")
    if now.position:
        print(f"  waiting in {' > '.join(now.position.trail)} for {now.position.step}")
    else:
        print("  finished")


now: Advanced = loops.start("A")
show(now)

for value in ["1", "2", "7", "3", "4", "5"]:
    if now.position is None:
        break
    reported = loops.report(now.state, now.position.step, value)
    print(f"\nreport {now.position.step} = {value}: {reported.refusal or 'accepted'}")
    show(reported)
    now = reported

print(f"\nresult: {json.dumps(loops.result(now.state), separators=(',', ':'))}")
