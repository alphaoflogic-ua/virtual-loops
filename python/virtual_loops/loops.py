from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, NotRequired, TypeAlias, TypedDict, TypeVar, final

Json: TypeAlias = "str | int | float | bool | None | list[Json] | dict[str, Json]"
T = TypeVar("T")

# What goes into the state is a TypedDict: a plain dict, ready for json.dumps.


class CheckRef(TypedDict):
    """A check is named, not inlined, so that an opened loop stays plain JSON and can be stored."""

    use: str
    expected: NotRequired[Json]


@final
class ValueStep(TypedDict):
    """Closed by a value that passes a check."""

    id: str
    goal: str
    check: CheckRef


@final
class LoopStep(TypedDict):
    """Closed by the result of another loop."""

    id: str
    goal: str
    opens: str
    input: Json


Step: TypeAlias = ValueStep | LoopStep


class OpenedLoop(TypedDict):
    loop: str
    input: Json
    steps: list[Step]


class State(TypedDict):
    """Everything there is to save. Keys are paths of step ids: "" is the root, "left/right" is two levels down."""

    opened: dict[str, OpenedLoop]
    closed: dict[str, Json]


@dataclass(frozen=True)
class LoopDefinition:
    rules: str
    """What the model is told while this loop is the open one."""
    steps: Callable[[Json], Sequence[Step]]
    """Called once, when the loop opens. The steps are then frozen in the state; the rest is read live."""
    result: Callable[[dict[str, Json], Json], Json] = lambda values, _input: values
    """What the loop hands to the step that opened it. Default: the values of its steps, by id."""


Check: TypeAlias = Callable[[str, Json], str | None]
"""Returns None, or the reason of the refusal. The model reads the reason, so never put the answer in it."""


@dataclass(frozen=True)
class Position:
    """Where the process waits. Computed from the state, never stored in it."""

    trail: list[str]
    """The names of the open loops, outermost first."""
    rules: str
    step: str
    """The path of the open step: what the model passes to `report`."""
    goal: str


@dataclass(frozen=True)
class LoopEvent:
    type: Literal["opened", "closed"]
    path: str
    value: Json
    """The name of the loop that opened, or the value that closed the step."""


@dataclass(frozen=True)
class Advanced:
    state: State
    position: Position | None
    """None: the root loop is finished."""
    events: list[LoopEvent]


@dataclass(frozen=True)
class Reported(Advanced):
    refusal: str | None
    """None: the value was accepted."""


STEP_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
MAX_DEPTH = 100


def join(path: str, step_id: str) -> str:
    return f"{path}/{step_id}" if path else step_id


def look_up(table: Mapping[str, T], name: str, kind: str) -> T:
    if name not in table:
        raise LookupError(f'Unknown {kind} "{name}"')
    return table[name]


def assert_steps(loop: str, steps: Sequence[Step]) -> None:
    seen: set[str] = set()
    for step in steps:
        if not STEP_ID.fullmatch(step["id"]):
            raise ValueError(f'Loop "{loop}": "{step["id"]}" is not a valid step id')
        if step["id"] in seen:
            raise ValueError(f'Loop "{loop}": step "{step["id"]}" is listed twice')
        seen.add(step["id"])


@dataclass(frozen=True)
class Loops:
    """The definitions. It holds no progress: every method takes a state and returns a new one."""

    loops: Mapping[str, LoopDefinition]
    checks: Mapping[str, Check]

    def start(self, loop: str, input: Json = None) -> Advanced:
        started = self.advance({"opened": {"": self._open(loop, input)}, "closed": {}})
        return Advanced(started.state, started.position, [LoopEvent("opened", "", loop), *started.events])

    def advance(self, state: State) -> Advanced:
        """Walks from the root to the first open step, opening and closing loops on the way."""
        state = {"opened": {**state["opened"]}, "closed": {**state["closed"]}}
        events: list[LoopEvent] = []

        def walk(path: str, outer: list[str]) -> Position | None:
            if len(outer) >= MAX_DEPTH:
                raise RecursionError(f"Loops nest deeper than {MAX_DEPTH}")
            opened = look_up(state["opened"], path, "opened loop")
            trail = [*outer, opened["loop"]]

            for step in opened["steps"]:
                at = join(path, step["id"])
                if at in state["closed"]:
                    continue

                # Stay: this step is waiting for a value.
                if "check" in step:
                    rules = look_up(self.loops, opened["loop"], "loop").rules
                    return Position(trail, rules, at, step["goal"])

                # Down: another loop does this step.
                if at not in state["opened"]:
                    state["opened"][at] = self._open(step["opens"], step["input"])
                    events.append(LoopEvent("opened", at, step["opens"]))
                waiting = walk(at, trail)
                if waiting:
                    return waiting

                # Up: that loop is finished, its result closes the step.
                value = self._compute_result(state, at)
                state["closed"][at] = value
                events.append(LoopEvent("closed", at, value))
            return None

        position = walk("", [])
        return Advanced(state, position, events)

    def report(self, state: State, step: str, value: str) -> Reported:
        """Checks a value for the open step and, if it passes, closes the step and advances."""
        now = self.advance(state)

        def refuse(reason: str) -> Reported:
            return Reported(now.state, now.position, now.events, reason)

        if now.position is None:
            return refuse("Every step is already closed.")
        if now.position.step != step:
            return refuse(f'The open step is "{now.position.step}".')

        path, _, step_id = step.rpartition("/")
        steps = look_up(now.state["opened"], path, "opened loop")["steps"]
        check = next(s["check"] for s in steps if "check" in s and s["id"] == step_id)
        reason = look_up(self.checks, check["use"], "check")(value, check.get("expected"))
        if reason is not None:
            return refuse(reason)

        after = self.advance({"opened": now.state["opened"], "closed": {**now.state["closed"], step: value}})
        events = [*now.events, LoopEvent("closed", step, value), *after.events]
        return Reported(after.state, after.position, events, None)

    def result(self, state: State) -> Json:
        """The root loop's result, or None while it is open."""
        now = self.advance(state)
        return None if now.position else self._compute_result(now.state, "")

    def _open(self, loop: str, input: Json) -> OpenedLoop:
        steps = list(look_up(self.loops, loop, "loop").steps(input))
        assert_steps(loop, steps)
        return {"loop": loop, "input": input, "steps": steps}

    def _compute_result(self, state: State, path: str) -> Json:
        opened = look_up(state["opened"], path, "opened loop")
        values = {
            step["id"]: look_up(state["closed"], join(path, step["id"]), "closed step") for step in opened["steps"]
        }
        return look_up(self.loops, opened["loop"], "loop").result(values, opened["input"])
