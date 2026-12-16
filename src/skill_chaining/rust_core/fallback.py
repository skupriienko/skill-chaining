"""Pure-Python deterministic fallback matching the Rust skill-chain-rs kernel."""

from __future__ import annotations

import heapq
from collections import deque
from typing import Any


def has_cycle_py(nodes: list[str], edges: list[tuple[str, str]]) -> bool:
    """Iterative 3-color DFS cycle detection (safe on 10,000+ node graphs)."""
    adj: dict[str, list[str]] = {n: [] for n in nodes}
    for u, v in edges:
        adj.setdefault(u, []).append(v)
        adj.setdefault(v, [])
    state: dict[str, int] = {}
    for start in sorted(adj):
        if state.get(start, 0) != 0:
            continue
        stack: list[tuple[str, int]] = [(start, 0)]
        state[start] = 1
        while stack:
            node, idx = stack.pop()
            nbrs = adj.get(node, ())
            if idx < len(nbrs):
                nxt = nbrs[idx]
                stack.append((node, idx + 1))
                st = state.get(nxt, 0)
                if st == 1:
                    return True
                if st == 0:
                    state[nxt] = 1
                    stack.append((nxt, 0))
            else:
                state[node] = 2
    return False


def toposort_py(nodes: list[str], edges: list[tuple[str, str]]) -> list[str] | None:
    """Deterministic lexicographic Kahn topological sort; None if cyclic."""
    adj: dict[str, set[str]] = {n: set() for n in nodes}
    indeg: dict[str, int] = {n: 0 for n in nodes}
    for u, v in edges:
        adj.setdefault(u, set())
        indeg.setdefault(u, 0)
        adj.setdefault(v, set())
        indeg.setdefault(v, 0)
        if v not in adj[u]:
            adj[u].add(v)
            indeg[v] += 1
    heap = [n for n, d in indeg.items() if d == 0]
    heapq.heapify(heap)
    order: list[str] = []
    while heap:
        cur = heapq.heappop(heap)
        order.append(cur)
        for nxt in sorted(adj[cur]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                heapq.heappush(heap, nxt)
    return order if len(order) == len(indeg) else None


def shortest_path_py(
    nodes: list[str],
    edges: list[tuple[str, str, int]],
    source: str,
    target: str,
) -> list[str] | None:
    """Deterministic Dijkstra shortest path over positive integer millicosts."""
    node_set = set(nodes)
    if source not in node_set or target not in node_set:
        return None
    if source == target:
        return [source]
    adj: dict[str, list[tuple[str, int]]] = {n: [] for n in nodes}
    for u, v, cost in edges:
        adj.setdefault(u, []).append((v, max(1, int(cost))))
        adj.setdefault(v, [])
    dist: dict[str, int] = {source: 0}
    prev: dict[str, str] = {}
    heap: list[tuple[int, str]] = [(0, source)]
    while heap:
        d, u = heapq.heappop(heap)
        if u == target:
            path = [target]
            cur = target
            while cur in prev:
                cur = prev[cur]
                path.append(cur)
                if cur == source:
                    break
            path.reverse()
            return path
        if d > dist.get(u, 10**18):
            continue
        for v, w in adj.get(u, ()):
            nd = d + w
            if nd < dist.get(v, 10**18):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(heap, (nd, v))
    return None


def fuzz_fsm_py(
    states: list[str],
    start: str,
    terminals: list[str],
    transitions: list[tuple[str, str]],
    *,
    trials: int = 200,
    seed: int = 42,
) -> dict[str, Any]:
    """Validate 7 StateFuzz invariants and execute seeded random walks."""
    violations: list[str] = []
    state_set = set(states)
    if len(states) < 2 or len(states) > 32:
        violations.append(f"states_count_out_of_range:{len(states)}")
    if len(state_set) != len(states):
        violations.append("duplicate_states")
    if start not in state_set:
        violations.append(f"missing_start:{start}")
    if not terminals:
        violations.append("missing_terminals")
    term_set = set(terminals)
    for t in terminals:
        if t not in state_set:
            violations.append(f"unknown_terminal:{t}")

    fwd: dict[str, list[str]] = {s: [] for s in states}
    rev: dict[str, list[str]] = {s: [] for s in states}
    for u, v in transitions:
        if u not in state_set or v not in state_set:
            violations.append(f"unknown_edge:{u}->{v}")
            continue
        fwd[u].append(v)
        rev[v].append(u)

    for s in states:
        out_len = len(fwd[s])
        if s in term_set and out_len > 0:
            violations.append(f"terminal_has_outgoing:{s}")
        elif s not in term_set and out_len == 0:
            violations.append(f"non_terminal_deadlock:{s}")

    if start in state_set:
        reach: set[str] = {start}
        q: deque[str] = deque([start])
        while q:
            cur = q.popleft()
            for nxt in fwd[cur]:
                if nxt not in reach:
                    reach.add(nxt)
                    q.append(nxt)
        for s in states:
            if s not in reach:
                violations.append(f"unreachable_from_start:{s}")

    can_term: set[str] = {t for t in term_set if t in state_set}
    rq: deque[str] = deque(can_term)
    while rq:
        cur = rq.popleft()
        for prev in rev[cur]:
            if prev not in can_term:
                can_term.add(prev)
                rq.append(prev)
    for s in states:
        if s not in can_term:
            violations.append(f"cannot_reach_terminal:{s}")

    if violations:
        return {
            "ok": True,
            "valid": False,
            "trials": trials,
            "passed_trials": 0,
            "max_steps_observed": 0,
            "violations": violations,
            "backend": "python",
        }

    max_steps = max(len(states) * 10, 100)
    rng = seed if seed != 0 else 0x9E3779B97F4A7C15
    mask = (1 << 64) - 1
    passed_trials = 0
    max_obs = 0
    for _ in range(trials):
        cur = start
        steps = 0
        while cur not in term_set and steps < max_steps:
            nbrs = fwd[cur]
            if not nbrs:
                break
            rng ^= (rng << 13) & mask
            rng ^= (rng >> 7) & mask
            rng ^= (rng << 17) & mask
            cur = nbrs[rng % len(nbrs)]
            steps += 1
        if steps > max_obs:
            max_obs = steps
        if cur in term_set:
            passed_trials += 1

    return {
        "ok": True,
        "valid": passed_trials == trials,
        "trials": trials,
        "passed_trials": passed_trials,
        "max_steps_observed": max_obs,
        "violations": [],
        "backend": "python",
    }
