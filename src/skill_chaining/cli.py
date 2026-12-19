"""Command-line interface (`skill-chain`) for skill-chaining."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .models import PathModality, SkillNode, SkillPhase
from .orchestrator import INTENT_PHASES, SkillChainOrchestrator, compact_json_output
from .statefuzz_engine import SkillStateFuzzValidator, extract_fsm_from_markdown
from .workflows import list_workflows, recommend_workflows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="skill-chain", description="Autonomous StateFuzz skill-chaining CLI"
    )
    parser.add_argument(
        "--skills-dir", type=Path, default=Path("skills"), help="Directory of */SKILL.md modules"
    )
    parser.add_argument("--packs-file", type=Path, default=None, help="Optional packs.yaml manifest")
    parser.add_argument("--db-path", type=Path, default=None, help="Optional SQLite FTS5 store path")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Index skills into FTS5 database")
    sub.add_parser("summary", help="Show indexed skill mesh summary").add_argument(
        "--json", action="store_true"
    )
    sub.add_parser("mesh-check", help="Verify full any-to-any mesh connectivity").add_argument(
        "--json", action="store_true"
    )
    sub.add_parser("catalog", help="List indexed skills by phase").add_argument("--json", action="store_true")

    p_search = sub.add_parser("search", help="Search skills matching a query")
    p_search.add_argument("query")
    p_search.add_argument("--limit", type=int, default=12)

    p_fr = sub.add_parser("friends", help="List complementary skills")
    p_fr.add_argument("skill_id")

    p_op = sub.add_parser("opponents", help="List critic/verifier skills")
    p_op.add_argument("skill_id")

    p_nb = sub.add_parser("neighbors", help="Inspect multi-hop mesh neighborhood")
    p_nb.add_argument("skill_id")
    p_nb.add_argument("--hops", type=int, default=2)

    p_path = sub.add_parser("path", help="Find shortest & alternative mesh paths between two skills")
    p_path.add_argument("source_skill")
    p_path.add_argument("target_skill")
    p_path.add_argument("-k", type=int, default=3)

    p_wf = sub.add_parser("workflows", help="List generic 4-modality workflows")
    p_wf.add_argument("--modality", default=None, choices=[m.value for m in PathModality])

    p_rec = sub.add_parser("recommend", help="Recommend workflows for a goal")
    p_rec.add_argument("query")
    p_rec.add_argument("--modality", default=None, choices=[m.value for m in PathModality])
    p_rec.add_argument("--limit", type=int, default=5)

    p_onb = sub.add_parser("onboard", help="Validate and onboard a custom skill definition")
    p_onb.add_argument("--id", required=True)
    p_onb.add_argument("--phase", default="EXECUTE", choices=[p.value for p in SkillPhase])
    p_onb.add_argument("--category", default="general")
    p_onb.add_argument("--desc", required=True)
    p_onb.add_argument("--mutating", action="store_true")

    p_fuzz = sub.add_parser("fuzz", help="Fuzz-verify a Markdown plan or SKILL.md YAML FSM")
    p_fuzz.add_argument("plan_path", type=Path)
    p_fuzz.add_argument("--trials", type=int, default=200)
    p_fuzz.add_argument("--seed", type=int, default=42)
    p_fuzz.add_argument("--json", action="store_true")

    p_run = sub.add_parser("run", help="Compile and StateFuzz-verify a skill chain")
    p_run.add_argument("query")
    p_run.add_argument("-i", "--intent", default="auto", choices=sorted(INTENT_PHASES))
    p_run.add_argument("-m", "--mutate", action="store_true")
    p_run.add_argument("--public", "--human-facing", dest="human_facing", action="store_true")
    p_run.add_argument("--trials", type=int, default=200)
    p_run.add_argument("--token-budget", type=int, default=16000)
    p_run.add_argument("--max-skills", type=int, default=6)
    p_run.add_argument("--full", action="store_true")
    p_run.add_argument("--mermaid", action="store_true")

    p_bench = sub.add_parser("benchmark", help="Run 100-point benchmark")
    p_bench.add_argument("--trials", type=int, default=200)

    args = parser.parse_args(argv)
    if args.command == "fuzz":
        spec = extract_fsm_from_markdown(args.plan_path)
        report = SkillStateFuzzValidator().fuzz_spec(spec, trials=args.trials, seed=args.seed)
        print(json.dumps(report, indent=2))
        return 0 if report.get("valid") else 1
    if args.command == "workflows":
        wfs = [w.to_dict() for w in list_workflows(args.modality)]
        print(compact_json_output({"count": len(wfs), "workflows": wfs}))
        return 0
    if args.command == "recommend":
        recs = recommend_workflows(args.query, modality=args.modality, limit=args.limit)
        print(compact_json_output({"query": args.query, "count": len(recs), "recommendations": recs}))
        return 0

    orch = SkillChainOrchestrator.from_directory(
        args.skills_dir,
        packs_file=args.packs_file,
        db_path=args.db_path,
    )

    if args.command in {"init", "summary"}:
        print(compact_json_output(orch.mesh.summary()))
        return 0
    if args.command == "mesh-check":
        rep = orch.mesh.connectivity_report()
        print(compact_json_output(rep))
        return 0 if rep["isolated_count"] == 0 and rep["connected_components"] <= 1 else 1
    if args.command == "catalog":
        rows = [
            {"skill_id": n.skill_id, "phase": n.phase.value, "category": n.category}
            for n in sorted(orch.mesh.nodes.values(), key=lambda x: x.skill_id)
        ]
        print(compact_json_output({"count": len(rows), "skills": rows[:80]}))
        return 0
    if args.command == "search":
        hits = orch.mesh.search(args.query, limit=args.limit)
        print(
            compact_json_output(
                {
                    "query": args.query,
                    "count": len(hits),
                    "hits": [
                        {"skill_id": h.skill_id, "phase": h.phase.value, "description": h.description[:120]}
                        for h in hits
                    ],
                }
            )
        )
        return 0
    if args.command == "friends":
        print(compact_json_output({"skill_id": args.skill_id, "friends": orch.mesh.friends(args.skill_id)}))
        return 0
    if args.command == "opponents":
        print(
            compact_json_output({"skill_id": args.skill_id, "opponents": orch.mesh.opponents(args.skill_id)})
        )
        return 0
    if args.command == "neighbors":
        print(compact_json_output(orch.mesh.neighbors(args.skill_id, hops=args.hops)))
        return 0
    if args.command == "path":
        paths = orch.mesh.alternative_paths(args.source_skill, args.target_skill, k=args.k)
        print(
            compact_json_output(
                {
                    "source": args.source_skill,
                    "target": args.target_skill,
                    "found": bool(paths),
                    "paths": paths,
                }
            )
        )
        return 0 if paths else 1
    if args.command == "onboard":
        node = SkillNode(
            skill_id=args.id,
            description=args.desc,
            phase=SkillPhase(args.phase),
            category=args.category,
            mutating=bool(args.mutating),
        )
        orch.mesh.add_node(node)
        orch.mesh.ensure_connected_mesh()
        if orch.db is not None:
            orch.db.upsert_all(list(orch.mesh.nodes.values()), orch.mesh.edges)
        print(
            compact_json_output(
                {"ok": True, "onboarded": node.skill_id, "total_skills": len(orch.mesh.nodes)}
            )
        )
        return 0
    if args.command == "run":
        res = orch.run(
            args.query,
            intent=args.intent,
            allow_mutation=bool(args.mutate),
            human_facing=bool(args.human_facing),
            trials=args.trials,
            token_budget=args.token_budget,
            max_skills=args.max_skills,
        )
        payload = res.to_dict(compact=not args.full)
        if args.mermaid and res.mermaid:
            payload["mermaid"] = res.mermaid
        print(compact_json_output(payload))
        return 0 if res.status == "SUCCESS" else 1
    if args.command == "benchmark":
        print(compact_json_output(orch.benchmark(trials=args.trials)))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
