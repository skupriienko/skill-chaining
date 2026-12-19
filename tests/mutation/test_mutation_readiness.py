"""Mutation-killing boundary tests for all 7 StateFuzz FSM invariants."""

from __future__ import annotations

from skill_chaining.rust_core import fuzz_fsm_py


def test_all_seven_statefuzz_invariant_boundaries() -> None:
    # 1. States count < 2
    assert "states_count_out_of_range:1" in fuzz_fsm_py(["only"], "only", ["only"], [])["violations"]
    # 2. Missing start
    assert "missing_start:nope" in fuzz_fsm_py(["a", "b"], "nope", ["b"], [("a", "b")])["violations"]
    # 3. Missing terminals
    assert "missing_terminals" in fuzz_fsm_py(["a", "b"], "a", [], [("a", "b")])["violations"]
    # 4. Non-terminal deadlock
    assert (
        "non_terminal_deadlock:dead"
        in fuzz_fsm_py(["a", "dead", "b"], "a", ["b"], [("a", "dead"), ("a", "b")])["violations"]
    )
    # 5. Terminal with outgoing edge
    assert (
        "terminal_has_outgoing:b"
        in fuzz_fsm_py(["a", "b"], "a", ["b"], [("a", "b"), ("b", "a")])["violations"]
    )
    # 6. Unreachable from start
    assert (
        "unreachable_from_start:orphan"
        in fuzz_fsm_py(["a", "orphan", "b"], "a", ["b"], [("a", "b"), ("orphan", "b")])["violations"]
    )
    # 7. Unknown edge endpoint
    assert (
        "unknown_edge:a->ghost"
        in fuzz_fsm_py(["a", "b"], "a", ["b"], [("a", "b"), ("a", "ghost")])["violations"]
    )
