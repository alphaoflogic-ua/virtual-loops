"""An incident runbook.

A service is healthy when everything it needs is healthy and its own reading is within the
limit, so `verify` opens itself, as deep as the dependencies go.
"""

import math
from dataclasses import dataclass

from virtual_loops import Json, LoopDefinition, Loops, Step


@dataclass(frozen=True)
class Service:
    needs: list[str]
    reading: str
    below: int


SERVICES = {
    "checkout": Service(needs=["payments"], reading="error rate, in percent", below=1),
    "payments": Service(needs=["database"], reading="p95 latency, in milliseconds", below=300),
    "database": Service(needs=[], reading="disk usage, in percent", below=85),
}


def below(value: str, limit: Json) -> str | None:
    assert isinstance(limit, (int, float))
    try:
        reading = float(value)
    except ValueError:
        reading = math.nan
    if not math.isfinite(reading):
        return "The value must be a plain number."
    return None if reading < limit else f"{value} is not below {limit}. Fix it and read it again."


def verify_steps(name: Json) -> list[Step]:
    service = SERVICES[str(name)]
    needs: list[Step] = [
        {"id": need, "goal": f"{need} is healthy", "opens": "verify", "input": need} for need in service.needs
    ]
    return [
        *needs,
        {
            "id": "reading",
            "goal": f"{name}: {service.reading}, below {service.below}",
            "check": {"use": "below", "expected": service.below},
        },
    ]


runbook = Loops(
    checks={"below": below},
    loops={
        "verify": LoopDefinition(
            rules=(
                "Help the on-call engineer get this one reading within its limit. "
                "Explain, suggest commands, discuss causes. Do not move on to other services."
            ),
            steps=verify_steps,
            result=lambda _values, name: f"{name} is healthy",
        ),
    },
)
