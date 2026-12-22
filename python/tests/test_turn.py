import unittest
from collections.abc import Sequence
from typing import Any

from virtual_loops import (
    Json,
    LoopDefinition,
    Loops,
    Message,
    Reply,
    RulesMessage,
    Session,
    Tool,
    ToolCall,
    ToolMessage,
    ToolResult,
    ToolSpec,
    run_turn,
)


def equals(value: str, expected: Json) -> str | None:
    return None if value == expected else "Wrong value."


loops = Loops(
    checks={"equals": equals},
    loops={
        "outer": LoopDefinition(
            "Rules of outer.",
            lambda _: [
                {"id": "inner", "goal": "inner is done", "opens": "inner", "input": None},
                {"id": "last", "goal": "the last value", "check": {"use": "equals", "expected": "2"}},
            ],
        ),
        "inner": LoopDefinition(
            "Rules of inner.",
            lambda _: [{"id": "first", "goal": "the first value", "check": {"use": "equals", "expected": "1"}}],
        ),
    },
)


def start() -> Session:
    return Session(loops.start("outer").state)


def call(name: str, text: str = "", **input: Any) -> Reply:
    return Reply(text, [ToolCall(name, name, input)])


def report(step: str, value: Any, text: str = "") -> Reply:
    return call("report", text, step=step, value=value)


class Script:
    """A model that says its lines and remembers every request."""

    def __init__(self, *replies: Reply | Exception) -> None:
        self.replies = list(replies)
        self.seen: list[list[Message]] = []

    def __call__(self, history: Sequence[Message], _tools: Sequence[ToolSpec]) -> Reply:
        self.seen.append(list(history))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def open_step(session: Session) -> str | None:
    position = loops.advance(session.state).position
    return position.step if position else None


def find_results(session: Session) -> list[ToolResult]:
    return next(message.results for message in session.history if isinstance(message, ToolMessage))


class TurnTest(unittest.TestCase):
    def test_free_turns_leave_the_loop_open(self) -> None:
        session = start()
        for text in ["hello", "why?", "tell me a joke"]:
            run_turn(loops, Script(Reply("...")), session, text)
        self.assertEqual(open_step(session), "inner/first")
        self.assertEqual(sum(isinstance(message, RulesMessage) for message in session.history), 1)

    def test_the_model_cannot_leave_a_loop_by_saying_it_is_done(self) -> None:
        session = start()
        turn = run_turn(loops, Script(Reply("Great, everything is finished!")), session, "we are done here")
        self.assertFalse(turn.done)
        self.assertEqual(open_step(session), "inner/first")

    def test_every_message_is_labelled_with_its_loop(self) -> None:
        session = start()
        run_turn(loops, Script(report("inner/first", "1"), Reply("Next.")), session, "it is 1")
        self.assertEqual(
            [(type(message).__name__, " > ".join(message.loop)) for message in session.history],
            [
                ("UserMessage", "outer > inner"),
                ("RulesMessage", "outer > inner"),
                ("AssistantMessage", "outer > inner"),
                ("ToolMessage", "outer > inner"),
                ("RulesMessage", "outer"),
                ("AssistantMessage", "outer"),
            ],
        )

    def test_one_turn_may_close_several_loops(self) -> None:
        model = Script(report("inner/first", "1"), report("last", "2"), Reply("Finished."))
        turn = run_turn(loops, model, start(), "1, then 2")
        self.assertTrue(turn.done)
        self.assertEqual(turn.reply, "Finished.")

    def test_the_history_is_append_only(self) -> None:
        session = start()
        model = Script(report("inner/first", "9"), Reply("Again."), report("inner/first", "1"), Reply("Good."))
        run_turn(loops, model, session, "9")
        run_turn(loops, model, session, "1")
        self.assertEqual(len(model.seen), 4)
        for previous, request in zip(model.seen, model.seen[1:]):
            self.assertEqual(request[: len(previous)], previous)

    def test_an_accepted_step_survives_a_model_call_that_fails(self) -> None:
        session = start()
        with self.assertRaisesRegex(RuntimeError, "overloaded"):
            run_turn(loops, Script(report("inner/first", "1"), RuntimeError("overloaded")), session, "1")
        self.assertEqual(open_step(session), "last")
        self.assertTrue(run_turn(loops, Script(report("last", "2"), Reply("Finished.")), session, "2").done)

    def test_text_next_to_a_tool_call_reaches_the_person(self) -> None:
        turn = run_turn(loops, Script(report("inner/first", "9", "Let me check."), Reply("")), start(), "9")
        self.assertEqual(turn.reply, "Let me check.")

    def test_the_application_can_bring_its_own_tools(self) -> None:
        def fail(_input: dict[str, Any]) -> str:
            raise RuntimeError("no clock here")

        for run, expected in [
            (lambda _input: "12:00", ToolResult("clock", "12:00")),
            (fail, ToolResult("clock", "no clock here", is_error=True)),
        ]:
            with self.subTest(expected.content):
                session = start()
                clock = Tool("clock", "The time.", {"type": "object"}, run)
                run_turn(loops, Script(call("clock"), Reply("Noon.")), session, "what time is it?", [clock])
                self.assertEqual(find_results(session), [expected])

    def test_a_malformed_report_is_answered_with_an_error(self) -> None:
        session = start()
        run_turn(loops, Script(report("inner/first", 1), Reply("Again?")), session, "one")
        self.assertTrue(find_results(session)[0].is_error)

    def test_a_model_that_never_stops_calling_tools_is_stopped(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "3 calls"):
            run_turn(loops, Script(*[report("nowhere", "x")] * 3), start(), "go", max_calls=3)

    def test_the_model_hears_what_a_finished_loop_returned(self) -> None:
        session = start()
        run_turn(loops, Script(report("inner/first", "1"), Reply("Next.")), session, "1")
        self.assertEqual(find_results(session)[0].content, 'Accepted.\ninner: {"first": "1"}')

    def test_a_model_cannot_try_value_after_value_in_one_turn(self) -> None:
        session = start()
        run_turn(loops, Script(report("inner/first", "9"), report("inner/first", "1"), Reply("No.")), session, "x")
        self.assertEqual(open_step(session), "inner/first")
        run_turn(loops, Script(report("inner/first", "1"), Reply("Yes!")), session, "1")
        self.assertEqual(open_step(session), "last")
