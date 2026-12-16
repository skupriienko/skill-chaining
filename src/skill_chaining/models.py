"""Data models, enums, and input-bounds validation for skill-chaining."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

MAX_ID_LEN = 128
MAX_QUERY_LEN = 65536
MAX_STDOUT_CHARS = 8000


class SkillPhase(str, Enum):
    """Canonical execution phase for a skill inside a StateFuzz-verified chain."""

    DISCOVER = "DISCOVER"
    PLAN = "PLAN"
    EXECUTE = "EXECUTE"
    CRITIQUE = "CRITIQUE"
    VERIFY = "VERIFY"
    MUTATION_GATE = "MUTATION_GATE"
    SYNTHESIZE = "SYNTHESIZE"
    HALT = "HALT"


class EdgeKind(str, Enum):
    """Directed relationship edge kinds between skill nodes in the SkillMesh."""

    COMPLEMENTS = "COMPLEMENTS"
    CRITIQUES = "CRITIQUES"
    PIPES_TO = "PIPES_TO"
    PACK_SIBLING = "PACK_SIBLING"
    BRIDGES_DOMAIN = "BRIDGES_DOMAIN"
    POLISHES_OUTPUT = "POLISHES_OUTPUT"


class PathModality(str, Enum):
    """Modality of a skill workflow path."""

    UNIVERSAL = "universal"
    USUAL = "usual"
    POSSIBLE = "possible"
    DESIRED = "desired"


PHASE_ORDER: dict[SkillPhase, int] = {
    SkillPhase.DISCOVER: 0,
    SkillPhase.PLAN: 1,
    SkillPhase.EXECUTE: 2,
    SkillPhase.CRITIQUE: 3,
    SkillPhase.VERIFY: 4,
    SkillPhase.MUTATION_GATE: 5,
    SkillPhase.SYNTHESIZE: 6,
    SkillPhase.HALT: 7,
}


def validate_identifier(value: str, *, field_name: str = "id") -> str:
    """Reject null bytes, ASCII control chars, empty strings, and >128-char IDs."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    if "\x00" in value or any(ord(ch) < 0x20 for ch in value):
        raise ValueError(f"{field_name} contains forbidden control characters")
    cleaned = value.strip()
    if len(cleaned) > MAX_ID_LEN:
        raise ValueError(f"{field_name} exceeds {MAX_ID_LEN} characters")
    return cleaned


def validate_query(query: str) -> str:
    """Validate query bounds (<= 65536 chars, zero NUL bytes)."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if "\x00" in query:
        raise ValueError("query contains NUL byte")
    if len(query) > MAX_QUERY_LEN:
        raise ValueError(f"query exceeds {MAX_QUERY_LEN} characters")
    return query.strip()


def validate_weight(weight: float, *, field_name: str = "weight") -> float:
    """Validate finite capability/edge weight in [0.0, 100.0]."""
    val = float(weight)
    if not math.isfinite(val) or val < 0.0 or val > 100.0:
        raise ValueError(f"{field_name} must be finite within [0.0, 100.0], got {weight!r}")
    return val


@dataclass(frozen=True)
class SkillNode:
    """Indexed representation of one SKILL.md module."""

    skill_id: str
    description: str
    phase: SkillPhase = SkillPhase.EXECUTE
    category: str = "general"
    tags: tuple[str, ...] = ()
    triggers: tuple[str, ...] = ()
    complements: tuple[str, ...] = ()
    packs: tuple[str, ...] = ()
    domains: tuple[str, ...] = ()
    mutating: bool = False
    token_cost_est: int = 400
    capability_gain: float = 1.5
    source_path: str = ""
    is_symlink: bool = False

    def __post_init__(self) -> None:
        validate_identifier(self.skill_id, field_name="skill_id")
        validate_weight(self.capability_gain, field_name="capability_gain")
        if self.token_cost_est < 1:
            raise ValueError("token_cost_est must be >= 1")


def is_eloquence_or_comm_skill(node: SkillNode) -> bool:
    """Return True if this skill performs human/public prose, rhetoric, or communication polishing."""
    sid = node.skill_id.lower()
    if "eloquence" in sid or node.category == "communication":
        return True
    blob = f"{sid} {' '.join(node.tags)}".lower()
    return any(
        kw in blob
        for kw in (
            "eloquence",
            "plain-language",
            "human-prose",
            "avoid-ai-writing",
            "publishing-craft",
            "rhetoric",
            "copywriting",
            "storytelling",
            "executive-memo",
        )
    )


@dataclass(frozen=True)
class SkillEdge:
    """Directed weighted edge between two skills."""

    source: str
    target: str
    kind: EdgeKind
    weight: float = 1.0
    reason: str = ""

    def __post_init__(self) -> None:
        validate_identifier(self.source, field_name="source")
        validate_identifier(self.target, field_name="target")
        validate_weight(self.weight, field_name="weight")


@dataclass(frozen=True)
class SkillChainStep:
    """Single step in an executed or planned multi-skill chain."""

    step_index: int
    skill_id: str
    phase: SkillPhase
    summary: str
    token_cost_est: int
    symbios_signal: str
    status: str = "OK"


@dataclass(frozen=True)
class StateFuzzReport:
    """Verification report from 7-invariant StateFuzz FSM + oracle checks."""

    valid: bool
    trials: int
    passed_trials: int
    max_steps_observed: int
    violations: tuple[str, ...] = ()
    generator_critic_ok: bool = True
    mutation_gate_ok: bool = True
    progress_ok: bool = True
    eloquence_gate_ok: bool = True
    backend: str = "python"


@dataclass
class SkillChainResult:
    """Structured output returned by SkillChainOrchestrator.run()."""

    status: str
    query: str
    intent: str
    chain_length: int
    steps: list[SkillChainStep] = field(default_factory=list)
    statefuzz: StateFuzzReport | None = None
    tokens_saved_ratio: float = 0.0
    progress_margin: float = 0.0
    total_token_cost: int = 0
    human_facing: bool = False
    workflow_id: str = ""
    filament_thread: dict[str, Any] = field(default_factory=dict)
    synthesis: str = ""
    reason: str = ""
    mermaid: str = ""

    def to_dict(self, *, compact: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": self.status,
            "query": self.query[:240] if compact else self.query,
            "intent": self.intent,
            "human_facing": self.human_facing,
            "chain_length": self.chain_length,
            "execution_steps": [
                {
                    "step_index": s.step_index,
                    "skill_id": s.skill_id,
                    "phase": s.phase.value,
                    "status": s.status,
                    "token_cost_est": s.token_cost_est,
                    "symbios_signal": s.symbios_signal,
                    "summary": s.summary[:180] if compact else s.summary,
                }
                for s in self.steps
            ],
            "tokens_saved_ratio": round(self.tokens_saved_ratio, 4),
            "progress_margin": round(self.progress_margin, 4),
            "total_token_cost": self.total_token_cost,
            "filament_thread": self.filament_thread,
            "synthesis": self.synthesis[:1800] if compact else self.synthesis,
        }
        if self.workflow_id:
            payload["workflow_id"] = self.workflow_id
        if self.statefuzz is not None:
            payload["statefuzz"] = {
                "valid": self.statefuzz.valid,
                "trials": self.statefuzz.trials,
                "passed_trials": self.statefuzz.passed_trials,
                "max_steps_observed": self.statefuzz.max_steps_observed,
                "violations": list(self.statefuzz.violations),
                "generator_critic_ok": self.statefuzz.generator_critic_ok,
                "mutation_gate_ok": self.statefuzz.mutation_gate_ok,
                "progress_ok": self.statefuzz.progress_ok,
                "eloquence_gate_ok": self.statefuzz.eloquence_gate_ok,
                "backend": self.statefuzz.backend,
            }
        if self.reason:
            payload["reason"] = self.reason
        if self.mermaid and not compact:
            payload["mermaid"] = self.mermaid
        return payload
