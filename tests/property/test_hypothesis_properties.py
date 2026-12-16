"""Hypothesis property tests for DAG cycles, compaction ceiling, and FSM invariants."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from skill_chaining import MAX_STDOUT_CHARS, compact_json_output
from skill_chaining.rust_core import has_cycle_py, toposort_py


@given(n=st.integers(min_value=2, max_value=25))
def test_strictly_forward_dag_never_cyclic(n: int) -> None:
    nodes = [f"n{i}" for i in range(n)]
    edges = [(f"n{i}", f"n{i + 1}") for i in range(n - 1)]
    assert has_cycle_py(nodes, edges) is False
    order = toposort_py(nodes, edges)
    assert order is not None
    assert len(order) == n


@given(text=st.text(min_size=0, max_size=20000))
def test_compact_json_never_exceeds_8kb(text: str) -> None:
    out = compact_json_output({"synthesis": text, "execution_steps": [{"summary": text}] * 8})
    assert len(out) <= MAX_STDOUT_CHARS
