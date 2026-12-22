"""The whole pattern with a scripted model, so it runs without a key and prints the same every time.

Watch the turns that close nothing: the model is free to talk, but only the code can let it out.
"""

import json

from virtual_loops import AssistantMessage, Reply, Session, ToolCall, ToolMessage, UserMessage, run_turn

from .runbook import runbook

DATABASE = "payments/database/reading"


def report(step: str, value: str) -> Reply:
    return Reply("", [ToolCall(f"{step}={value}", "report", {"step": step, "value": value})])


SCRIPT: list[tuple[str, list[Reply]]] = [
    (
        "Checkout is failing. Where do I start?",
        [Reply("At the bottom: the database. What does its disk usage say?")],
    ),
    (
        "How do I see that?",
        [Reply("Run `df -h` on the database host and read the Use% column of the data volume.")],
    ),
    (
        "97%. Is that bad?",
        [
            report(DATABASE, "97"),
            Reply("Yes, it is nearly full. Old write-ahead logs are the usual cause. Shall we look there?"),
        ],
    ),
    (
        "I think it is fine now, let us move on.",
        [Reply("Let us make sure first: what does `df -h` say now?")],
    ),
    (
        "It says 61.",
        [report(DATABASE, "61"), Reply("The database is healthy. What is the p95 latency of payments?")],
    ),
    (
        "180 ms, and the checkout error rate is down to 0.2%.",
        [
            report("payments/reading", "180"),
            report("reading", "0.2"),
            Reply("Everything is within its limits. The incident is over."),
        ],
    ),
]

session = Session(runbook.start("verify", "checkout").state)

for user, replies in SCRIPT:
    before = len(session.history)
    script = iter(replies)
    run_turn(runbook, lambda _history, _tools: next(script), session, user)

    for message in session.history[before:]:
        depth = "  │ " * len(message.loop)
        if isinstance(message, UserMessage):
            print(f"{depth}user   {message.text}")
        if isinstance(message, AssistantMessage):
            if message.text:
                print(f"{depth}model  {message.text}")
            for call in message.calls:
                print(f"{depth}report {call.input['step']} = {call.input['value']}")
        if isinstance(message, ToolMessage):
            for result in message.results:
                print(f"{depth}code   {result.content}")
    print()

print(f"result: {json.dumps(runbook.result(session.state))}")
