"""Main multi-skill chain compiler, StateFuzz verifier, and 8KB compactor."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .db import SkillDatabase
from .filament import SkillFilamentThread
from .mesh import SkillMesh
from .models import (
    MAX_STDOUT_CHARS,
    PHASE_ORDER,
    SkillChainResult,
    SkillChainStep,
    SkillNode,
    SkillPhase,
    is_eloquence_or_comm_skill,
    validate_query,
)
from .scanner import scan_skills_directory
from .statefuzz_engine import SkillStateFuzzValidator, is_human_or_public_query
from .workflows import WorkflowBlueprint

INTENT_PHASES: dict[str, tuple[SkillPhase, ...]] = {
    "auto": (
        SkillPhase.DISCOVER,
        SkillPhase.PLAN,
        SkillPhase.EXECUTE,
        SkillPhase.CRITIQUE,
        SkillPhase.VERIFY,
        SkillPhase.SYNTHESIZE,
    ),
    "investigation": (SkillPhase.DISCOVER, SkillPhase.CRITIQUE, SkillPhase.VERIFY, SkillPhase.SYNTHESIZE),
    "research": (SkillPhase.DISCOVER, SkillPhase.PLAN, SkillPhase.VERIFY, SkillPhase.SYNTHESIZE),
    "planning": (SkillPhase.DISCOVER, SkillPhase.PLAN, SkillPhase.CRITIQUE, SkillPhase.SYNTHESIZE),
    "implementation": (
        SkillPhase.DISCOVER,
        SkillPhase.PLAN,
        SkillPhase.EXECUTE,
        SkillPhase.CRITIQUE,
        SkillPhase.VERIFY,
        SkillPhase.SYNTHESIZE,
    ),
    "refactoring": (
        SkillPhase.DISCOVER,
        SkillPhase.EXECUTE,
        SkillPhase.CRITIQUE,
        SkillPhase.VERIFY,
        SkillPhase.SYNTHESIZE,
    ),
    "review": (SkillPhase.DISCOVER, SkillPhase.CRITIQUE, SkillPhase.VERIFY, SkillPhase.SYNTHESIZE),
    "security_audit": (SkillPhase.DISCOVER, SkillPhase.CRITIQUE, SkillPhase.VERIFY, SkillPhase.SYNTHESIZE),
    "release": (
        SkillPhase.DISCOVER,
        SkillPhase.PLAN,
        SkillPhase.EXECUTE,
        SkillPhase.CRITIQUE,
        SkillPhase.VERIFY,
        SkillPhase.MUTATION_GATE,
        SkillPhase.SYNTHESIZE,
    ),
    "documentation": (SkillPhase.DISCOVER, SkillPhase.EXECUTE, SkillPhase.CRITIQUE, SkillPhase.SYNTHESIZE),
    "communication": (SkillPhase.DISCOVER, SkillPhase.PLAN, SkillPhase.CRITIQUE, SkillPhase.SYNTHESIZE),
    "publishing": (
        SkillPhase.DISCOVER,
        SkillPhase.EXECUTE,
        SkillPhase.CRITIQUE,
        SkillPhase.VERIFY,
        SkillPhase.SYNTHESIZE,
    ),
}


def compact_json_output(payload: dict[str, Any], *, limit: int = MAX_STDOUT_CHARS) -> str:
    """Serialize JSON strictly within the 8,000-character context ceiling."""
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if len(text) <= limit:
        return text
    trimmed = dict(payload)
    trimmed["synthesis"] = str(trimmed.get("synthesis", ""))[:400] + "..."
    steps = list(trimmed.get("execution_steps") or [])
    for st in steps:
        if isinstance(st, dict) and "summary" in st:
            st["summary"] = str(st["summary"])[:72]
    text = json.dumps(trimmed, indent=2, ensure_ascii=False)
    if len(text) <= limit:
        return text
    trimmed["execution_steps"] = steps[:4]
    text = json.dumps(trimmed, separators=(",", ":"), ensure_ascii=False)
    return text[:limit]


class SkillChainOrchestrator:
    """Compiles, StateFuzz-verifies, and executes token-efficient interconnected skill chains."""

    def __init__(
        self,
        mesh: SkillMesh,
        *,
        db: SkillDatabase | None = None,
        validator: SkillStateFuzzValidator | None = None,
    ) -> None:
        self.mesh = mesh
        self.db = db
        self.validator = validator or SkillStateFuzzValidator(mesh.kernel)

    @classmethod
    def from_directory(
        cls,
        skills_dir: Path,
        *,
        packs_file: Path | None = None,
        db_path: Path | None = None,
    ) -> SkillChainOrchestrator:
        nodes, edges = scan_skills_directory(skills_dir, packs_file=packs_file)
        mesh = SkillMesh()
        for n in nodes:
            mesh.add_node(n)
        for e in edges:
            mesh.add_edge(e)
        mesh.ensure_connected_mesh()
        db: SkillDatabase | None = None
        if db_path is not None:
            db = SkillDatabase(db_path)
            db.upsert_all(nodes, mesh.edges)
        return cls(mesh, db=db)

    def _pick_eloquence_skill(self, query: str, exclude_ids: set[str]) -> SkillNode | None:
        eloq_nodes = [
            n
            for n in self.mesh.nodes.values()
            if is_eloquence_or_comm_skill(n) and n.skill_id not in exclude_ids
        ]
        if not eloq_nodes:
            return None
        scored = self.mesh.search(f"eloquence {query}", limit=30)
        for cand in scored:
            if is_eloquence_or_comm_skill(cand) and cand.skill_id not in exclude_ids:
                return cand
        eloq_nodes.sort(key=lambda n: (0 if "eloquence" in n.skill_id.lower() else 1, n.skill_id))
        return eloq_nodes[0]

    def select_chain(
        self,
        query: str,
        *,
        intent: str = "auto",
        human_facing: bool = False,
        max_skills: int = 6,
    ) -> list[SkillNode]:
        clean_q = validate_query(query)
        target_phases = INTENT_PHASES.get(intent, INTENT_PHASES["auto"])
        needs_eloquence = is_human_or_public_query(clean_q, intent, human_facing=human_facing)

        candidates: list[SkillNode] = []
        if self.db is not None:
            fts_ids = self.db.search_fts(clean_q, limit=24)
            for sid in fts_ids:
                if sid in self.mesh.nodes:
                    candidates.append(self.mesh.nodes[sid])
        if not candidates:
            candidates = self.mesh.search(clean_q, limit=24)

        chosen: list[SkillNode] = []
        used_ids: set[str] = set()

        for phase in target_phases:
            match = next((c for c in candidates if c.phase == phase and c.skill_id not in used_ids), None)
            if match is None:
                pool = [
                    n for n in self.mesh.nodes.values() if n.phase == phase and n.skill_id not in used_ids
                ]
                if pool:
                    pool.sort(key=lambda n: (-n.capability_gain, n.token_cost_est, n.skill_id))
                    match = pool[0]
            if match is not None:
                chosen.append(match)
                used_ids.add(match.skill_id)
            if len(chosen) >= max_skills:
                break

        has_exec = any(n.phase in {SkillPhase.EXECUTE, SkillPhase.MUTATION_GATE} for n in chosen)
        has_critic = any(n.phase in {SkillPhase.CRITIQUE, SkillPhase.VERIFY} for n in chosen)
        if has_exec and not has_critic:
            critic_node: SkillNode | None = None
            for n in chosen:
                for opp in self.mesh.opponents(n.skill_id):
                    cand = self.mesh.nodes.get(str(opp["skill_id"]))
                    if cand is not None and cand.skill_id not in used_ids:
                        critic_node = cand
                        break
                if critic_node is not None:
                    break
            if critic_node is None:
                pool = [
                    n
                    for n in self.mesh.nodes.values()
                    if n.phase in {SkillPhase.CRITIQUE, SkillPhase.VERIFY} and n.skill_id not in used_ids
                ]
                if pool:
                    pool.sort(key=lambda n: n.skill_id)
                    critic_node = pool[0]
            if critic_node is not None:
                chosen.append(critic_node)
                used_ids.add(critic_node.skill_id)

        chosen.sort(key=lambda n: (PHASE_ORDER[n.phase], n.skill_id))

        # Mandatory Terminal Eloquence Gate: place eloquence skill in chain[-2:] when public/human-facing
        if needs_eloquence:
            eloq_in_tail = any(is_eloquence_or_comm_skill(n) for n in chosen[-2:])
            if not eloq_in_tail:
                existing_eloq = [n for n in chosen if is_eloquence_or_comm_skill(n)]
                if existing_eloq:
                    eloq_node = existing_eloq[0]
                    chosen = [n for n in chosen if n.skill_id != eloq_node.skill_id]
                else:
                    eloq_node_opt = self._pick_eloquence_skill(clean_q, used_ids)
                    if eloq_node_opt is None:
                        return chosen
                    eloq_node = eloq_node_opt
                    if len(chosen) >= max_skills:
                        chosen = chosen[:-1]
                # Place right at the end (or before MUTATION_GATE/release export) so it is strictly in chain[-2:]
                if chosen and chosen[-1].mutating:
                    chosen.insert(len(chosen) - 1, eloq_node)
                else:
                    chosen.append(eloq_node)
        return chosen

    def run(
        self,
        query: str,
        *,
        intent: str = "auto",
        allow_mutation: bool = False,
        human_facing: bool = False,
        trials: int = 200,
        token_budget: int = 16000,
        max_skills: int = 6,
        workflow_id: str = "",
    ) -> SkillChainResult:
        clean_q = validate_query(query)
        effective_human = is_human_or_public_query(clean_q, intent, human_facing=human_facing)
        chain = self.select_chain(
            clean_q,
            intent=intent,
            human_facing=effective_human,
            max_skills=max_skills,
        )
        if not chain:
            return SkillChainResult(
                status="REJECTED",
                query=clean_q,
                intent=intent,
                human_facing=effective_human,
                chain_length=0,
                workflow_id=workflow_id,
                reason="no_skills_indexed",
            )

        mesh_has_eloq = any(is_eloquence_or_comm_skill(n) for n in self.mesh.nodes.values())
        sf_report = self.validator.verify_chain(
            chain,
            allow_mutation=allow_mutation,
            human_facing=effective_human,
            mesh_has_eloquence=mesh_has_eloq,
            token_budget=token_budget,
            trials=trials,
        )
        if not sf_report.mutation_gate_ok:
            return SkillChainResult(
                status="REJECTED",
                query=clean_q,
                intent=intent,
                human_facing=effective_human,
                chain_length=len(chain),
                statefuzz=sf_report,
                workflow_id=workflow_id,
                reason="MUTATION_GATE_BLOCKED: pass --mutate / allow_mutation=True for mutating skill chain",
            )
        if not sf_report.valid:
            return SkillChainResult(
                status="REJECTED",
                query=clean_q,
                intent=intent,
                human_facing=effective_human,
                chain_length=len(chain),
                statefuzz=sf_report,
                workflow_id=workflow_id,
                reason=f"STATEFUZZ_VIOLATION: {', '.join(sf_report.violations)}",
            )

        thread = SkillFilamentThread(f"skill-chain-{intent}")
        steps: list[SkillChainStep] = []
        for idx, node in enumerate(chain):
            sig = thread.record_step(node.skill_id, node.phase.value, "OK")
            steps.append(
                SkillChainStep(
                    step_index=idx,
                    skill_id=node.skill_id,
                    phase=node.phase,
                    summary=node.description[:140],
                    token_cost_est=node.token_cost_est,
                    symbios_signal=sig,
                )
            )

        total_cost = sum(n.token_cost_est for n in chain)
        all_corpus_cost = max(total_cost + 1, sum(n.token_cost_est for n in self.mesh.nodes.values()))
        saved_ratio = max(0.0, 1.0 - (total_cost / all_corpus_cost))
        cap_gain = sum(n.capability_gain for n in chain)
        progress_margin = cap_gain - (total_cost / max(1, token_budget))

        chain_names = " -> ".join(f"{n.skill_id}[{n.phase.value}]" for n in chain)
        synthesis = (
            f"Compiled {len(chain)}-skill StateFuzz-verified chain ({sf_report.passed_trials}/{sf_report.trials} walks, "
            f"backend={sf_report.backend}, human_facing={effective_human}): {chain_names}."
        )
        return SkillChainResult(
            status="SUCCESS",
            query=clean_q,
            intent=intent,
            human_facing=effective_human,
            chain_length=len(chain),
            steps=steps,
            statefuzz=sf_report,
            tokens_saved_ratio=saved_ratio,
            progress_margin=progress_margin,
            total_token_cost=total_cost,
            workflow_id=workflow_id,
            filament_thread=thread.summary(),
            synthesis=synthesis,
            mermaid=self.mesh.to_mermaid(chain),
        )

    def bind_workflow(
        self,
        blueprint: WorkflowBlueprint,
        *,
        allow_mutation: bool = False,
        trials: int = 200,
    ) -> SkillChainResult:
        """Bind a generic WorkflowBlueprint onto the live SkillMesh and StateFuzz-verify it."""
        combined_q = f"{blueprint.title}: " + " ".join(q for _, q in blueprint.role_queries)
        return self.run(
            combined_q,
            intent="release"
            if blueprint.mutating
            else ("documentation" if blueprint.human_facing else "auto"),
            allow_mutation=allow_mutation,
            human_facing=blueprint.human_facing,
            trials=trials,
            max_skills=max(5, len(blueprint.role_queries)),
            workflow_id=blueprint.workflow_id,
        )

    def benchmark(self, *, trials: int = 200) -> dict[str, Any]:
        """Run 100-point benchmark across context savings, StateFuzz, DAG safety, and ceiling."""
        res = self.run("Verify code security and refactor tests", intent="refactoring", trials=trials)
        ctx_pts = 30.0 if res.tokens_saved_ratio >= 0.5 else round(30.0 * res.tokens_saved_ratio, 1)
        fuzz_pts = (
            25.0 if (res.statefuzz and res.statefuzz.valid and res.statefuzz.passed_trials == trials) else 0.0
        )
        dag_pts = 20.0 if not self.mesh.has_cycle() else 0.0
        critic_pts = 15.0 if (res.statefuzz and res.statefuzz.generator_critic_ok) else 0.0
        cap_pts = 10.0 if len(compact_json_output(res.to_dict(compact=True))) <= MAX_STDOUT_CHARS else 0.0
        score = ctx_pts + fuzz_pts + dag_pts + critic_pts + cap_pts
        return {
            "score": score,
            "max_score": 100.0,
            "total_skills": len(self.mesh.nodes),
            "total_edges": len(self.mesh.edges),
            "connected_components": len(self.mesh.connected_components()),
            "breakdown": {
                "context_savings": ctx_pts,
                "statefuzz_walks": fuzz_pts,
                "dag_acyclic": dag_pts,
                "generator_critic": critic_pts,
                "output_ceiling": cap_pts,
            },
        }
