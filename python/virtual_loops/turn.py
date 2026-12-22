from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeAlias

from .loops import LoopEvent, Loops, Position, State


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    id: str
    content: str
    is_error: bool = False


# Every message carries the trail of the virtual loop it was said in. The model never sees the label.


@dataclass(frozen=True)
class UserMessage:
    text: str
    loop: list[str]


@dataclass(frozen=True)
class AssistantMessage:
    text: str
    calls: list[ToolCall]
    loop: list[str]
    raw: Any = None


@dataclass(frozen=True)
class ToolMessage:
    results: list[ToolResult]
    loop: list[str]


@dataclass(frozen=True)
class RulesMessage:
    text: str
    loop: list[str]


Message: TypeAlias = UserMessage | AssistantMessage | ToolMessage | RulesMessage


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class Tool(ToolSpec):
    """The model sees what `run` raises as well as what it returns. Its input comes from the model: check it."""

    run: Callable[[dict[str, Any]], str]


@dataclass(frozen=True)
class Reply:
    text: str
    calls: list[ToolCall] = field(default_factory=list)
    raw: Any = None
    """The provider's own content, kept so that it can be sent back untouched."""


Model: TypeAlias = Callable[[Sequence[Message], Sequence[ToolSpec]], Reply]
"""One call to an LLM: the history and the tools in, a reply out."""


@dataclass
class Session:
    state: State
    history: list[Message] = field(default_factory=list)


@dataclass(frozen=True)
class Turn:
    reply: str
    done: bool


REPORT = ToolSpec(
    name="report",
    description=(
        "Report the value the person gave for the open step. Pass what they meant, even if you think it "
        "is wrong: the code checks it. Do not call this when they gave no value; just keep talking."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "step": {"type": "string", "description": "The open step, exactly as it was named to you."},
            "value": {"type": "string", "description": "The value, without the words around it."},
        },
        "required": ["step", "value"],
        "additionalProperties": False,
    },
)


def describe(position: Position | None) -> str:
    if position is None:
        return "Every step is closed. Wrap up in a sentence or two."
    return "\n".join(
        [
            f"You are now in: {' > '.join(position.trail)}",
            position.rules,
            f'Open step: "{position.step}" ({position.goal})',
            "Take as many turns as you need. Only an accepted report closes the step.",
        ]
    )


def run_turn(
    loops: Loops,
    model: Model,
    session: Session,
    text: str,
    tools: Sequence[Tool] = (),
    max_calls: int = 20,
    on_event: Callable[[LoopEvent], None] = lambda _event: None,
) -> Turn:
    """The one real loop.

    It calls the model until the model has nothing more to run, and only ever appends to the
    history. The virtual loops open and close underneath it, inside `report`. The session is
    updated in place, so a step that was accepted survives a model call that fails.
    """
    history = session.history
    said: list[str] = []
    position = loops.advance(session.state).position
    wrong_value = False

    def trail() -> list[str]:
        return position.trail if position else []

    def tell_position() -> None:
        # Appended only when the position has changed, so the cached prefix of the prompt stays valid.
        told = next((message.text for message in reversed(history) if isinstance(message, RulesMessage)), None)
        now = describe(position)
        if now != told:
            history.append(RulesMessage(now, trail()))

    def run_report(call: ToolCall) -> ToolResult:
        nonlocal position, wrong_value
        step, value = call.input.get("step"), call.input.get("value")
        if not isinstance(step, str) or not isinstance(value, str):
            return ToolResult(call.id, 'Both "step" and "value" must be strings.', is_error=True)
        # Otherwise a model could try value after value until one passes.
        if wrong_value:
            return ToolResult(
                call.id, "Not checked. One wrong value per turn: answer the person first.", is_error=True
            )
        asked = position.step if position else None
        reported = loops.report(session.state, step, value)
        session.state = reported.state
        position = reported.position
        for event in reported.events:
            on_event(event)
        if reported.refusal is not None:
            wrong_value = step == asked
            return ToolResult(call.id, f"Not accepted. {reported.refusal}")

        finished = [
            f"{event.path}: {event.value if isinstance(event.value, str) else json.dumps(event.value)}"
            for event in reported.events
            if event.type == "closed" and event.path != step
        ]
        return ToolResult(call.id, "\n".join(["Accepted.", *finished]))

    def run_tool(call: ToolCall) -> ToolResult:
        tool = next((tool for tool in tools if tool.name == call.name), None)
        if tool is None:
            return ToolResult(call.id, f'There is no tool "{call.name}".', is_error=True)
        try:
            return ToolResult(call.id, tool.run(call.input))
        except Exception as error:
            # The model can explain a failed tool or try another way, so it hears about it.
            return ToolResult(call.id, str(error), is_error=True)

    history.append(UserMessage(text, trail()))
    tell_position()

    for _ in range(max_calls):
        reply = model(history, [REPORT, *tools])
        answer = AssistantMessage(reply.text, reply.calls, trail(), reply.raw)
        if reply.text:
            said.append(reply.text)

        if not reply.calls:
            if reply.text:
                history.append(answer)
            return Turn("\n\n".join(said), done=position is None)

        # In order, not in parallel: one report may open the step that the next one is for.
        results = [run_report(call) if call.name == REPORT.name else run_tool(call) for call in reply.calls]
        # Together, so that the history never holds a call without its result.
        history.extend([answer, ToolMessage(results, answer.loop)])
        tell_position()

    raise RuntimeError(f"The model made {max_calls} calls in one turn without answering")
