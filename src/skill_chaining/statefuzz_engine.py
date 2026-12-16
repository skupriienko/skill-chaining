"""StateFuzz 7-invariant FSM validator and skill-chain oracle engine."""

from __future__ import annotations

import importlib
import importlib.util
import re
from pathlib import Path
from typing import Any

from .models import SkillNode, SkillPhase, StateFuzzReport, is_eloquence_or_comm_skill
from .rust_core import RustKernelBridge
from .scanner import _safe_yaml_load

_YAML_FENCE_RE = re.compile(r"```ya?ml\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_HUMAN_PUBLIC_CUES_RE = re.compile(
    r"\b(public|human|humans|user|users|client|clients|customer|customers|"
    r"publish|send|email|post|article|report|memo|readme|docs|documentation|"
    r"changelog|announcement|release notes|presentation|speech|keynote|manuscript|"
    r"editorial|social|blog)\b",
    re.IGNORECASE,
)


def is_human_or_public_query(query: str, intent: str = "auto", *, human_facing: bool = False) -> bool:
    """Detect whether the workflow final output is public or sent to humans."""
    if human_facing:
        return True
    if intent in {"documentation", "release", "communication", "publishing"}:
        return True
    return bool(_HUMAN_PUBLIC_CUES_RE.search(query))


def build_execution_fsm(
    phases: list[SkillPhase],
    *,
    include_rework: bool = True,
) -> dict[str, Any]:
    """Compile an ordered list of SkillPhases into a 7-invariant-valid StateFuzz FSM."""
    ordered = list(dict.fromkeys(phases))
    if SkillPhase.DISCOVER not in ordered:
        ordered.insert(0, SkillPhase.DISCOVER)
    if SkillPhase.SYNTHESIZE not in ordered:
        ordered.append(SkillPhase.SYNTHESIZE)
    if SkillPhase.HALT not in ordered:
        ordered.append(SkillPhase.HALT)

    state_names = [f"{p.value.lower()}_s" for p in ordered]
    terminals = ["synthesize_s", "halt_s"]
    non_terminals = [s for s in state_names if s not in terminals]

    transitions: list[tuple[str, str]] = []
    for i in range(len(non_terminals)):
        cur = non_terminals[i]
        nxt = non_terminals[i + 1] if i + 1 < len(non_terminals) else "synthesize_s"
        transitions.append((cur, nxt))
        transitions.append((cur, "halt_s"))

    if include_rework and "critique_s" in state_names and "execute_s" in state_names:
        transitions.append(("critique_s", "execute_s"))

    return {
        "states": state_names,
        "start": state_names[0],
        "terminals": terminals,
        "transitions": transitions,
    }


def extract_fsm_from_markdown(md_path: Path) -> dict[str, Any]:
    """Extract the first YAML FSM spec (`states`, `start`, `terminals`, `transitions`) from Markdown."""
    text = md_path.read_text(encoding="utf-8", errors="replace")
    for match in _YAML_FENCE_RE.finditer(text):
        data = _safe_yaml_load(match.group(1))
        if all(k in data for k in ("states", "start", "terminals", "transitions")):
            raw_trans = data.get("transitions") or []
            edges: list[tuple[str, str]] = []
            for item in raw_trans:
                if isinstance(item, dict) and "from" in item and "to" in item:
                    edges.append((str(item["from"]), str(item["to"])))
                elif isinstance(item, str) and "->" in item:
                    u, v = item.split("->", 1)
                    edges.append((u.strip(), v.strip()))
            return {
                "states": [str(s) for s in (data.get("states") or [])],
                "start": str(data.get("start") or ""),
                "terminals": [str(t) for t in (data.get("terminals") or [])],
                "transitions": edges,
            }
    raise ValueError(f"No StateFuzz YAML block found in {md_path}")


class SkillStateFuzzValidator:
    """Validates FSMs (7 invariants + optional external statefuzz) and chain oracles."""

    def __init__(self, kernel: RustKernelBridge | None = None) -> None:
        self.kernel = kernel or RustKernelBridge()

    def fuzz_spec(
        self,
        spec: dict[str, Any],
        *,
        trials: int = 200,
        seed: int = 42,
    ) -> dict[str, Any]:
        states = [str(s) for s in spec.get("states", [])]
        start = str(spec.get("start", ""))
        terminals = [str(t) for t in spec.get("terminals", [])]
        raw_trans = spec.get("transitions", [])
        transitions: list[tuple[str, str]] = []
        for tr in raw_trans:
            if isinstance(tr, dict):
                transitions.append((str(tr["from"]), str(tr["to"])))
            else:
                transitions.append((str(tr[0]), str(tr[1])))

        if importlib.util.find_spec("statefuzz") is not None:
            sf_mod = importlib.import_module("statefuzz")
            validator_cls = getattr(sf_mod, "PlanFuzzValidator", None)
            if validator_cls is not None:
                sf_spec = {
                    "states": states,
                    "start": start,
                    "terminals": terminals,
                    "transitions": [{"from": u, "to": v} for u, v in transitions],
                }
                validator = validator_cls(sf_spec)
                sf_valid, invs = validator.validate_invariants()
                if not sf_valid:
                    return {
                        "ok": True,
                        "valid": False,
                        "trials": trials,
                        "passed_trials": 0,
                        "max_steps_observed": 0,
                        "violations": [str(x) for x in invs],
                        "backend": "statefuzz",
                    }

        return self.kernel.fuzz_fsm(
            states,
            start,
            terminals,
            transitions,
            trials=trials,
            seed=seed,
        )

    def verify_chain(
        self,
        chain: list[SkillNode],
        *,
        allow_mutation: bool = False,
        human_facing: bool = False,
        mesh_has_eloquence: bool = False,
        token_budget: int = 16000,
        trials: int = 200,
        seed: int = 42,
    ) -> StateFuzzReport:
        """Verify 7 StateFuzz invariants + Generator!=Critic + MutationGate + L_c<=L_d + Terminal Eloquence."""
        phases = [n.phase for n in chain]
        has_exec = any(p in {SkillPhase.EXECUTE, SkillPhase.MUTATION_GATE} for p in phases)
        has_critic = any(p in {SkillPhase.CRITIQUE, SkillPhase.VERIFY} for p in phases)
        generator_critic_ok = (not has_exec) or has_critic

        has_mut = any(n.mutating or n.phase == SkillPhase.MUTATION_GATE for n in chain)
        mutation_gate_ok = (not has_mut) or allow_mutation

        total_tokens = sum(n.token_cost_est for n in chain)
        cap_gain = sum(n.capability_gain for n in chain)
        cost_ratio = total_tokens / max(1, token_budget)
        progress_ok = (total_tokens <= token_budget) and (cap_gain >= cost_ratio)

        eloquence_gate_ok = True
        if human_facing and mesh_has_eloquence:
            eloquence_gate_ok = any(is_eloquence_or_comm_skill(n) for n in chain[-2:])

        fsm = build_execution_fsm(phases)
        fuzz_res = self.fuzz_spec(fsm, trials=trials, seed=seed)
        violations = list(fuzz_res.get("violations") or [])
        if not generator_critic_ok:
            violations.append("generator_equals_critic_violation")
        if not mutation_gate_ok:
            violations.append("mutation_gate_requires_allow_mutation")
        if not progress_ok:
            violations.append(f"progressology_budget_exceeded:{total_tokens}>{token_budget}")
        if not eloquence_gate_ok:
            violations.append("missing_terminal_eloquence_for_human_or_public_output")

        return StateFuzzReport(
            valid=(len(violations) == 0 and bool(fuzz_res.get("valid"))),
            trials=int(fuzz_res.get("trials", trials)),
            passed_trials=int(fuzz_res.get("passed_trials", 0)),
            max_steps_observed=int(fuzz_res.get("max_steps_observed", 0)),
            violations=tuple(violations),
            generator_critic_ok=generator_critic_ok,
            mutation_gate_ok=mutation_gate_ok,
            progress_ok=progress_ok,
            eloquence_gate_ok=eloquence_gate_ok,
            backend=str(fuzz_res.get("backend", "python")),
        )
