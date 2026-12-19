"""Stdio JSON-RPC 2.0 MCP server (`skill-chain-mcp`) with zero external deps."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .orchestrator import SkillChainOrchestrator, compact_json_output
from .statefuzz_engine import SkillStateFuzzValidator, extract_fsm_from_markdown
from .workflows import list_workflows, recommend_workflows

TOOLS: list[dict[str, Any]] = [
    {
        "name": "skill_chain_run",
        "description": "Compile and StateFuzz-verify a multi-skill workflow chain (enforces terminal eloquence for human/public outputs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "intent": {"type": "string", "default": "auto"},
                "allow_mutation": {"type": "boolean", "default": False},
                "human_facing": {"type": "boolean", "default": False},
                "trials": {"type": "integer", "default": 200},
            },
            "required": ["query"],
        },
    },
    {
        "name": "skill_chain_search",
        "description": "Search indexed skills by keyword, tag, or trigger.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "default": 12}},
            "required": ["query"],
        },
    },
    {
        "name": "skill_chain_relations",
        "description": "Return complementary friends and adversarial critic opponents for a skill.",
        "inputSchema": {
            "type": "object",
            "properties": {"skill_id": {"type": "string"}},
            "required": ["skill_id"],
        },
    },
    {
        "name": "skill_chain_path",
        "description": "Find shortest and alternative multi-hop paths between any two skills in the connected mesh.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_skill": {"type": "string"},
                "target_skill": {"type": "string"},
                "k": {"type": "integer", "default": 3},
            },
            "required": ["source_skill", "target_skill"],
        },
    },
    {
        "name": "skill_chain_workflows",
        "description": "List or recommend generic 4-modality workflows (universal, usual, possible, desired).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "default": ""},
                "modality": {"type": "string", "default": ""},
            },
        },
    },
    {
        "name": "skill_chain_fuzz",
        "description": "Run StateFuzz 7-invariant validation and seeded walks on a Markdown FSM spec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan_path": {"type": "string"},
                "trials": {"type": "integer", "default": 200},
            },
            "required": ["plan_path"],
        },
    },
    {
        "name": "skill_chain_summary",
        "description": "Return total skill counts, mesh connectivity, phase/category breakdown, and Rust availability.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def handle_mcp_request(
    req: dict[str, Any],
    orch: SkillChainOrchestrator,
) -> dict[str, Any] | None:
    method = str(req.get("method") or "")
    req_id = req.get("id")
    params = req.get("params") if isinstance(req.get("params"), dict) else {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "skill-chain-mcp", "version": "0.1.0"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = str(params.get("name") or "")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        data: dict[str, Any]
        if name == "skill_chain_run":
            res = orch.run(
                str(args.get("query", "")),
                intent=str(args.get("intent", "auto")),
                allow_mutation=bool(args.get("allow_mutation", False)),
                human_facing=bool(args.get("human_facing", False)),
                trials=int(args.get("trials", 200)),
            )
            data = res.to_dict(compact=True)
        elif name == "skill_chain_search":
            hits = orch.mesh.search(str(args.get("query", "")), limit=int(args.get("limit", 12)))
            data = {
                "count": len(hits),
                "hits": [{"skill_id": h.skill_id, "phase": h.phase.value} for h in hits],
            }
        elif name == "skill_chain_relations":
            sid = str(args.get("skill_id", ""))
            data = {"skill_id": sid, "friends": orch.mesh.friends(sid), "opponents": orch.mesh.opponents(sid)}
        elif name == "skill_chain_path":
            src = str(args.get("source_skill", ""))
            dst = str(args.get("target_skill", ""))
            paths = orch.mesh.alternative_paths(src, dst, k=int(args.get("k", 3)))
            data = {"source": src, "target": dst, "found": bool(paths), "paths": paths}
        elif name == "skill_chain_workflows":
            q = str(args.get("query", "")).strip()
            mod = str(args.get("modality", "")).strip() or None
            if q:
                data = {"query": q, "recommendations": recommend_workflows(q, modality=mod)}
            else:
                wfs = [w.to_dict() for w in list_workflows(mod)]
                data = {"count": len(wfs), "workflows": wfs}
        elif name == "skill_chain_fuzz":
            spec = extract_fsm_from_markdown(Path(str(args.get("plan_path", ""))))
            data = SkillStateFuzzValidator(orch.mesh.kernel).fuzz_spec(
                spec, trials=int(args.get("trials", 200))
            )
        elif name == "skill_chain_summary":
            data = orch.mesh.summary()
        else:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Unknown tool: {name}"},
            }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"content": [{"type": "text", "text": compact_json_output(data)}]},
        }
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown method: {method}"}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="skill-chain-mcp")
    parser.add_argument("--skills-dir", type=Path, default=Path("skills"))
    parser.add_argument("--packs-file", type=Path, default=None)
    args = parser.parse_args(argv)
    orch = SkillChainOrchestrator.from_directory(args.skills_dir, packs_file=args.packs_file)
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        req = json.loads(raw)
        resp = handle_mcp_request(req, orch)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
