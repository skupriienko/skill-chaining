"""Generic 4-modality workflow blueprints (universal, usual, possible, desired)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .models import PathModality, SkillPhase


@dataclass(frozen=True)
class WorkflowBlueprint:
    """Generic, domain-neutral skill workflow template."""

    workflow_id: str
    title: str
    modality: PathModality
    description: str
    role_queries: tuple[tuple[SkillPhase, str], ...]
    human_facing: bool = False
    mutating: bool = False
    utility_prior: float = 0.85

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_id": self.workflow_id,
            "title": self.title,
            "modality": self.modality.value,
            "description": self.description,
            "roles": [{"phase": ph.value, "query": q} for ph, q in self.role_queries],
            "human_facing": self.human_facing,
            "mutating": self.mutating,
            "utility_prior": self.utility_prior,
        }


GENERIC_WORKFLOWS: tuple[WorkflowBlueprint, ...] = (
    # --- UNIVERSAL (4) ---
    WorkflowBlueprint(
        workflow_id="univ-spec-build-verify",
        title="Spec -> Build -> Critique -> Verify",
        modality=PathModality.UNIVERSAL,
        description="Universal engineering loop with discovery, spec planning, execution, adversarial review, and test verification.",
        role_queries=(
            (SkillPhase.DISCOVER, "search codebase docs"),
            (SkillPhase.PLAN, "architecture spec plan"),
            (SkillPhase.EXECUTE, "implement python"),
            (SkillPhase.CRITIQUE, "code review security audit"),
            (SkillPhase.VERIFY, "test tdd verify"),
        ),
        utility_prior=0.96,
    ),
    WorkflowBlueprint(
        workflow_id="univ-debug-root-cause",
        title="Diagnose -> Reproduce -> Fix -> Regression Test",
        modality=PathModality.UNIVERSAL,
        description="Universal systematic debugging and regression verification workflow.",
        role_queries=(
            (SkillPhase.DISCOVER, "search debug logs"),
            (SkillPhase.CRITIQUE, "debug root cause"),
            (SkillPhase.EXECUTE, "patch fix"),
            (SkillPhase.VERIFY, "test regression"),
        ),
        utility_prior=0.94,
    ),
    WorkflowBlueprint(
        workflow_id="univ-research-to-brief",
        title="Deep Research -> Evidence Audit -> Eloquence Brief",
        modality=PathModality.UNIVERSAL,
        description="Universal research pipeline culminating in human-ready prose polishing.",
        role_queries=(
            (SkillPhase.DISCOVER, "research deep search"),
            (SkillPhase.PLAN, "structure analysis"),
            (SkillPhase.CRITIQUE, "evidence verify"),
            (SkillPhase.SYNTHESIZE, "eloquence human prose"),
        ),
        human_facing=True,
        utility_prior=0.93,
    ),
    WorkflowBlueprint(
        workflow_id="univ-safe-release-publish",
        title="Verify -> Security Gate -> Eloquence Notes -> Release",
        modality=PathModality.UNIVERSAL,
        description="Universal gated release workflow with terminal eloquence notes for humans.",
        role_queries=(
            (SkillPhase.DISCOVER, "audit dependencies"),
            (SkillPhase.CRITIQUE, "security audit review"),
            (SkillPhase.VERIFY, "test verify"),
            (SkillPhase.EXECUTE, "eloquence changelog documentation"),
            (SkillPhase.MUTATION_GATE, "release publish"),
        ),
        human_facing=True,
        mutating=True,
        utility_prior=0.95,
    ),
    # --- USUAL (4) ---
    WorkflowBlueprint(
        workflow_id="usual-pr-review-refactor",
        title="Diff Scout -> Bug Audit -> Refactor -> Test",
        modality=PathModality.USUAL,
        description="Day-to-day pull request review and safe simplification pipeline.",
        role_queries=(
            (SkillPhase.DISCOVER, "diff search"),
            (SkillPhase.CRITIQUE, "review bug security"),
            (SkillPhase.EXECUTE, "simplify refactor"),
            (SkillPhase.VERIFY, "test verify"),
        ),
        utility_prior=0.90,
    ),
    WorkflowBlueprint(
        workflow_id="usual-api-service-delivery",
        title="Schema Spec -> Service Build -> Security Scan -> Test",
        modality=PathModality.USUAL,
        description="Standard backend/API feature delivery pipeline.",
        role_queries=(
            (SkillPhase.PLAN, "api architecture spec"),
            (SkillPhase.EXECUTE, "implement api"),
            (SkillPhase.CRITIQUE, "security owasp"),
            (SkillPhase.VERIFY, "test integration"),
        ),
        utility_prior=0.89,
    ),
    WorkflowBlueprint(
        workflow_id="usual-public-docs-craft",
        title="Code Scout -> Draft Docs -> Review -> Eloquence Polish",
        modality=PathModality.USUAL,
        description="Standard public documentation and developer guide authoring.",
        role_queries=(
            (SkillPhase.DISCOVER, "search code"),
            (SkillPhase.EXECUTE, "documentation guide"),
            (SkillPhase.CRITIQUE, "review clarity"),
            (SkillPhase.SYNTHESIZE, "eloquence plain language"),
        ),
        human_facing=True,
        utility_prior=0.91,
    ),
    WorkflowBlueprint(
        workflow_id="usual-incident-postmortem",
        title="Log Search -> Root Cause -> Ratchet -> Human Summary",
        modality=PathModality.USUAL,
        description="Standard post-incident analysis and stakeholder report workflow.",
        role_queries=(
            (SkillPhase.DISCOVER, "search logs"),
            (SkillPhase.CRITIQUE, "root cause learn"),
            (SkillPhase.VERIFY, "test verify"),
            (SkillPhase.SYNTHESIZE, "eloquence executive memo"),
        ),
        human_facing=True,
        utility_prior=0.88,
    ),
    # --- POSSIBLE (4) ---
    WorkflowBlueprint(
        workflow_id="poss-divergent-ideation-to-pitch",
        title="Brainstorm -> Multi-Criteria Prune -> Prototype -> Eloquence Pitch",
        modality=PathModality.POSSIBLE,
        description="Divergent ideation bridged to structured selection and human-facing pitch.",
        role_queries=(
            (SkillPhase.DISCOVER, "brainstorm research"),
            (SkillPhase.PLAN, "decision criteria evaluate"),
            (SkillPhase.EXECUTE, "prototype design"),
            (SkillPhase.CRITIQUE, "review critique"),
            (SkillPhase.SYNTHESIZE, "eloquence persuasive"),
        ),
        human_facing=True,
        utility_prior=0.82,
    ),
    WorkflowBlueprint(
        workflow_id="poss-parallel-swarm-synthesis",
        title="Decompose -> Parallel Build -> Independent Audit -> Merge",
        modality=PathModality.POSSIBLE,
        description="Parallel multi-agent decomposition with independent verification.",
        role_queries=(
            (SkillPhase.PLAN, "parallel orchestrate"),
            (SkillPhase.EXECUTE, "implement subagent"),
            (SkillPhase.CRITIQUE, "skeptic audit"),
            (SkillPhase.VERIFY, "verify completion"),
        ),
        utility_prior=0.84,
    ),
    WorkflowBlueprint(
        workflow_id="poss-legacy-modernization",
        title="Archeology -> Contract Lock -> Incremental Rewrite -> Fuzz",
        modality=PathModality.POSSIBLE,
        description="Safe modernization of legacy modules under characterization tests.",
        role_queries=(
            (SkillPhase.DISCOVER, "codebase knowledge"),
            (SkillPhase.PLAN, "architecture contract"),
            (SkillPhase.EXECUTE, "refactor simplify"),
            (SkillPhase.VERIFY, "fuzz property test"),
        ),
        utility_prior=0.81,
    ),
    WorkflowBlueprint(
        workflow_id="poss-customer-discovery-launch",
        title="Discovery -> Positioning -> Audit -> Public Announcement",
        modality=PathModality.POSSIBLE,
        description="Product discovery bridged to positioning and public launch copy.",
        role_queries=(
            (SkillPhase.DISCOVER, "research customer"),
            (SkillPhase.PLAN, "strategy positioning"),
            (SkillPhase.CRITIQUE, "review audit"),
            (SkillPhase.SYNTHESIZE, "eloquence announcement"),
        ),
        human_facing=True,
        utility_prior=0.80,
    ),
    # --- DESIRED (4) ---
    WorkflowBlueprint(
        workflow_id="des-zero-defect-formal-pipeline",
        title="Socratic Spec -> TDD Red-Green -> StateFuzz -> Mutation Kill -> Audit",
        modality=PathModality.DESIRED,
        description="Aspirational high-assurance engineering loop with formal FSM and mutation verification.",
        role_queries=(
            (SkillPhase.DISCOVER, "clarify requirements"),
            (SkillPhase.PLAN, "spec plan"),
            (SkillPhase.EXECUTE, "tdd implement"),
            (SkillPhase.CRITIQUE, "security audit"),
            (SkillPhase.VERIFY, "fuzz mutation test"),
        ),
        utility_prior=0.97,
    ),
    WorkflowBlueprint(
        workflow_id="des-autonomous-research-publication",
        title="Literature Search -> Synthesis -> Peer Critique -> Verification -> Eloquence Manuscript",
        modality=PathModality.DESIRED,
        description="Gold-standard research-to-publication pipeline ending with human manuscript polish.",
        role_queries=(
            (SkillPhase.DISCOVER, "deep research literature"),
            (SkillPhase.PLAN, "synthesis design"),
            (SkillPhase.CRITIQUE, "evidence review"),
            (SkillPhase.VERIFY, "verify citations"),
            (SkillPhase.SYNTHESIZE, "eloquence manuscript prose"),
        ),
        human_facing=True,
        utility_prior=0.95,
    ),
    WorkflowBlueprint(
        workflow_id="des-closed-loop-kaizen-harness",
        title="Measure -> Execute -> Eval Judge -> Learn Ratchet -> Human Digest",
        modality=PathModality.DESIRED,
        description="Continuous self-improving workflow with rubric evaluation and human summary.",
        role_queries=(
            (SkillPhase.DISCOVER, "measure telemetry"),
            (SkillPhase.EXECUTE, "implement improve"),
            (SkillPhase.CRITIQUE, "eval judge"),
            (SkillPhase.VERIFY, "verify benchmark"),
            (SkillPhase.SYNTHESIZE, "eloquence report"),
        ),
        human_facing=True,
        utility_prior=0.92,
    ),
    WorkflowBlueprint(
        workflow_id="des-cross-disciplinary-synthesis",
        title="Cross-Domain Scout -> Tradeoff Matrix -> Build -> Critic -> Eloquence Briefing",
        modality=PathModality.DESIRED,
        description="Ideal cross-domain synthesis connecting distant skills into a human-ready briefing.",
        role_queries=(
            (SkillPhase.DISCOVER, "search cross domain"),
            (SkillPhase.PLAN, "decision tradeoff"),
            (SkillPhase.EXECUTE, "build prototype"),
            (SkillPhase.CRITIQUE, "critic review"),
            (SkillPhase.SYNTHESIZE, "eloquence executive"),
        ),
        human_facing=True,
        utility_prior=0.93,
    ),
)


def list_workflows(modality: str | None = None) -> list[WorkflowBlueprint]:
    """Return generic workflow blueprints filtered optionally by modality."""
    if not modality:
        return list(GENERIC_WORKFLOWS)
    mod_low = modality.strip().lower()
    return [wf for wf in GENERIC_WORKFLOWS if wf.modality.value == mod_low]


def recommend_workflows(
    query: str,
    *,
    modality: str | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Rank workflow blueprints via multi-criteria utility (keyword match + prior)."""
    terms = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
    pool = list_workflows(modality)
    ranked: list[tuple[float, WorkflowBlueprint]] = []
    for wf in pool:
        blob = (
            f"{wf.workflow_id} {wf.title} {wf.description} {' '.join(q for _, q in wf.role_queries)}".lower()
        )
        wf_terms = set(re.findall(r"[a-z0-9]{3,}", blob))
        overlap = len(terms & wf_terms)
        score = round((overlap * 0.25) + wf.utility_prior, 4)
        ranked.append((score, wf))
    ranked.sort(key=lambda item: (-item[0], item[1].workflow_id))
    return [{**wf.to_dict(), "score": score} for score, wf in ranked[:limit]]
