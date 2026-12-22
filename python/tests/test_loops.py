import copy
import json
import unittest
from collections.abc import Callable

from virtual_loops import Json, LoopDefinition, Loops, Step


def equals(value: str, expected: Json) -> str | None:
    return None if value == expected else "Wrong value."


def value(step_id: str, expected: str) -> Step:
    return {"id": step_id, "goal": f"the value of {step_id}", "check": {"use": "equals", "expected": expected}}


def loop(step_id: str, opens: str, input: Json = None) -> Step:
    return {"id": step_id, "goal": f"the result of {opens}", "opens": opens, "input": input}


def define(**steps: list[Step]) -> Loops:
    def always(own: list[Step]) -> Callable[[Json], list[Step]]:
        return lambda _input: own

    return Loops(
        checks={"equals": equals},
        loops={name: LoopDefinition(f"in {name}", always(own)) for name, own in steps.items()},
    )


nested = Loops(
    checks={"equals": equals},
    loops={
        "A": LoopDefinition("in A", lambda _: [value("a1", "1"), loop("left", "B"), loop("right", "B")]),
        "B": LoopDefinition(
            "in B",
            lambda _: [value("b1", "2"), loop("deep", "C")],
            lambda values, _: f"{values['b1']}+{values['deep']}",
        ),
        "C": LoopDefinition("in C", lambda _: [value("c1", "3")], lambda values, _: values["c1"]),
    },
)


class LoopsTest(unittest.TestCase):
    def test_stays_goes_down_and_comes_back_up(self) -> None:
        now = nested.start("A")
        for step, given, trail in [
            ("a1", "1", ["A", "B"]),
            ("left/b1", "2", ["A", "B", "C"]),
            ("left/deep/c1", "3", ["A", "B"]),
        ]:
            now = nested.report(now.state, step, given)
            assert now.position
            self.assertEqual(now.position.trail, trail)
        self.assertEqual(now.state["closed"]["left"], "2+3")
        assert now.position
        self.assertEqual(now.position.step, "right/b1")

    def test_the_same_loop_under_two_steps_keeps_two_states(self) -> None:
        state = nested.start("A").state
        for step, given in [("a1", "1"), ("left/b1", "2"), ("left/deep/c1", "3")]:
            state = nested.report(state, step, given).state
        self.assertNotIn("right/b1", state["closed"])
        self.assertIsNone(nested.result(state))
        for step, given in [("right/b1", "2"), ("right/deep/c1", "3")]:
            state = nested.report(state, step, given).state
        self.assertEqual(nested.result(state), {"a1": "1", "left": "2+3", "right": "2+3"})

    def test_a_refused_value_closes_nothing_and_says_why(self) -> None:
        state = nested.start("A").state
        refused = nested.report(state, "a1", "9")
        self.assertEqual(refused.refusal, "Wrong value.")
        self.assertEqual(refused.state, state)

    def test_only_the_open_step_can_be_reported(self) -> None:
        early = nested.report(nested.start("A").state, "left/b1", "2")
        self.assertIsNotNone(early.refusal)
        assert early.position
        self.assertEqual(early.position.step, "a1")

    def test_the_state_survives_json_and_gives_the_same_position(self) -> None:
        now = nested.report(nested.start("A").state, "a1", "1")
        self.assertEqual(nested.advance(json.loads(json.dumps(now.state))).position, now.position)

    def test_a_report_never_changes_the_state_it_was_given(self) -> None:
        state = nested.start("A").state
        before = copy.deepcopy(state)
        nested.report(state, "a1", "1")
        self.assertEqual(state, before)

    def test_steps_are_frozen_when_the_loop_opens(self) -> None:
        expected = ["1"]
        loops = Loops({"A": LoopDefinition("", lambda _: [value("a", expected[0])])}, {"equals": equals})
        state = loops.start("A").state
        expected[0] = "2"
        self.assertIsNone(loops.report(state, "a", "1").refusal)

    def test_a_loop_may_open_itself_as_deep_as_its_input_asks(self) -> None:
        def down(depth: Json) -> list[Step]:
            assert isinstance(depth, int)
            return [loop("next", "down", depth - 1) if depth > 1 else value("end", "x")]

        loops = Loops({"down": LoopDefinition("", down)}, {"equals": equals})
        now = loops.start("down", 40)
        assert now.position
        self.assertEqual(len(now.position.trail), 40)
        self.assertIsNone(loops.report(now.state, now.position.step, "x").position)

    def test_a_loop_that_opens_itself_for_ever_is_stopped(self) -> None:
        with self.assertRaisesRegex(RecursionError, "deeper than"):
            define(A=[loop("a", "A")]).start("A")

    def test_a_loop_with_no_steps_finishes_at_once(self) -> None:
        now = define(A=[loop("skip", "empty"), value("a", "1")], empty=[]).start("A")
        assert now.position
        self.assertEqual(now.position.step, "a")

    def test_mistakes_in_the_definitions_are_named(self) -> None:
        for steps, message in [
            ([value("a", "1"), value("a", "2")], "listed twice"),
            ([value("a/b", "1")], "not a valid step id"),
            ([loop("a", "missing")], 'Unknown loop "missing"'),
        ]:
            with self.subTest(message), self.assertRaisesRegex((ValueError, LookupError), message):
                define(A=steps).start("A")
