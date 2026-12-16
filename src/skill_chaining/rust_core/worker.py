"""Safe stdio worker bridge for `skill-chain-rs` with automatic Python fallback."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .fallback import fuzz_fsm_py, has_cycle_py, shortest_path_py, toposort_py


def find_rust_binary() -> Path | None:
    """Locate compiled `skill-chain-rs` binary near repo/venv or PATH."""
    pkg_root = Path(__file__).resolve().parents[3]
    candidates = [
        pkg_root / "rust" / "target" / "release" / "skill-chain-rs",
        pkg_root / "bin" / "skill-chain-rs",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    found = shutil.which("skill-chain-rs")
    return Path(found) if found else None


class RustKernelBridge:
    """Dispatches graph/FSM kernels to `skill-chain-rs --worker` with Python fallback."""

    def __init__(self, binary_path: Path | None = None) -> None:
        self.binary_path = binary_path if binary_path is not None else find_rust_binary()

    @property
    def rust_available(self) -> bool:
        return self.binary_path is not None and self.binary_path.is_file()

    def _call_worker(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        if not self.rust_available or self.binary_path is None:
            return None
        try:
            proc = subprocess.run(  # noqa: S603
                [str(self.binary_path), "--worker"],
                input=json.dumps(payload, separators=(",", ":")) + "\n",
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                return None
            data = json.loads(proc.stdout.strip().splitlines()[0])
            if isinstance(data, dict) and data.get("ok"):
                return data
        except (OSError, subprocess.SubprocessError, ValueError):
            return None
        return None

    def has_cycle(self, nodes: list[str], edges: list[tuple[str, str]]) -> bool:
        flat_edges: list[str] = []
        for u, v in edges:
            flat_edges.extend((u, v))
        resp = self._call_worker({"cmd": "has_cycle", "nodes": nodes, "edges": flat_edges})
        if resp is not None and "has_cycle" in resp:
            return bool(resp["has_cycle"])
        return has_cycle_py(nodes, edges)

    def toposort(self, nodes: list[str], edges: list[tuple[str, str]]) -> list[str] | None:
        flat_edges: list[str] = []
        for u, v in edges:
            flat_edges.extend((u, v))
        resp = self._call_worker({"cmd": "toposort", "nodes": nodes, "edges": flat_edges})
        if resp is not None and "cyclic" in resp:
            if resp["cyclic"]:
                return None
            order = resp.get("order")
            if isinstance(order, list):
                return [str(x) for x in order]
        return toposort_py(nodes, edges)

    def shortest_path(
        self,
        nodes: list[str],
        edges: list[tuple[str, str, int]],
        source: str,
        target: str,
    ) -> list[str] | None:
        flat_edges: list[str] = []
        for u, v, cost in edges:
            flat_edges.extend((u, v, str(max(1, int(cost)))))
        resp = self._call_worker(
            {
                "cmd": "shortest_path",
                "nodes": nodes,
                "edges": flat_edges,
                "source": source,
                "target": target,
            }
        )
        if resp is not None and "found" in resp:
            if not resp["found"]:
                return None
            raw = resp.get("path")
            if isinstance(raw, list):
                return [str(x) for x in raw]
        return shortest_path_py(nodes, edges, source, target)

    def fuzz_fsm(
        self,
        states: list[str],
        start: str,
        terminals: list[str],
        transitions: list[tuple[str, str]],
        *,
        trials: int = 200,
        seed: int = 42,
    ) -> dict[str, Any]:
        flat_trans: list[str] = []
        for u, v in transitions:
            flat_trans.extend((u, v))
        resp = self._call_worker(
            {
                "cmd": "fuzz_fsm",
                "states": states,
                "start": start,
                "terminals": terminals,
                "transitions": flat_trans,
                "trials": trials,
                "seed": seed,
            }
        )
        if resp is not None and "valid" in resp:
            resp["backend"] = "rust"
            return resp
        return fuzz_fsm_py(states, start, terminals, transitions, trials=trials, seed=seed)
