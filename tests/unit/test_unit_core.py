"""Unit tests for connected SkillMesh, 4-modality workflows, StateFuzz, Rust/Python parity, and eloquence gate."""

from __future__ import annotations

from pathlib import Path

from skill_chaining import (
    MAX_STDOUT_CHARS,
    EdgeKind,
    PathModality,
    RustKernelBridge,
    SkillChainOrchestrator,
    SkillEdge,
    SkillMesh,
    SkillNode,
    SkillPhase,
    SkillStateFuzzValidator,
    compact_json_output,
    is_eloquence_or_comm_skill,
    list_workflows,
    recommend_workflows,
    sanitize_token,
)
from skill_chaining.rust_core import fuzz_fsm_py, has_cycle_py, shortest_path_py, toposort_py


def test_connected_mesh_250_skills_and_pathfinding(tmp_path: Path) -> None:
    sdir = tmp_path / "skills"
    for i in range(250):
        d = sdir / f"skill-{i:03d}"
        d.mkdir(parents=True)
        if i == 249:
            desc = "eloquence plain language human prose polishing"
        elif i % 7 == 0:
            desc = f"audit review security {i}"
        elif i % 7 == 1:
            desc = f"test verify pytest {i}"
        elif i % 7 == 2:
            desc = f"search research scout {i}"
        else:
            desc = f"implement python module {i}"
        (d / "SKILL.md").write_text(
            f"---\nname: skill-{i:03d}\ndescription: {desc}\ntags: [agent, phase-{i % 7}]\n---\n",
            encoding="utf-8",
        )
    packs = tmp_path / "packs.yaml"
    packs.write_text(
        "version: 1\npacks:\n  - topic: core\n    skills: [skill-000, skill-001, skill-002]\n",
        encoding="utf-8",
    )
    orch = SkillChainOrchestrator.from_directory(sdir, packs_file=packs, db_path=tmp_path / "mesh.db")
    conn = orch.mesh.connectivity_report()
    assert conn["total_skills"] == 250
    assert conn["connected_components"] == 1
    assert conn["isolated_count"] == 0
    assert conn["pipeline_acyclic"] is True

    path = orch.mesh.find_path("skill-000", "skill-249")
    assert len(path) >= 2
    assert path[0] == "skill-000" and path[-1] == "skill-249"
    alt = orch.mesh.alternative_paths("skill-000", "skill-249", k=2)
    assert len(alt) >= 1

    res = orch.run("Research architecture and audit security", intent="implementation", trials=200)
    assert res.status == "SUCCESS"
    assert res.statefuzz is not None and res.statefuzz.passed_trials == 200
    assert len(compact_json_output(res.to_dict())) <= MAX_STDOUT_CHARS


def test_terminal_eloquence_gate_for_human_and_public_outputs(tmp_path: Path) -> None:
    sdir = tmp_path / "skills"
    for name, desc in [
        ("code-scout", "Search codebase."),
        ("patch-builder", "Implement python code."),
        ("security-auditor", "Review security."),
        ("eloquence-polish", "Eloquence plain language human prose crafting."),
    ]:
        d = sdir / name
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\n", encoding="utf-8")

    orch = SkillChainOrchestrator.from_directory(sdir)
    res = orch.run("Write public release announcement for users", human_facing=True, trials=100)
    assert res.status == "SUCCESS"
    assert res.human_facing is True
    assert res.statefuzz is not None and res.statefuzz.eloquence_gate_ok is True
    tail_nodes = [orch.mesh.nodes[st.skill_id] for st in res.steps[-2:]]
    assert any(is_eloquence_or_comm_skill(n) for n in tail_nodes)

    validator = SkillStateFuzzValidator()
    chain_without_eloq = [
        SkillNode(skill_id="code-scout", description="Search", phase=SkillPhase.DISCOVER),
        SkillNode(skill_id="patch-builder", description="Build", phase=SkillPhase.EXECUTE),
        SkillNode(skill_id="security-auditor", description="Audit", phase=SkillPhase.CRITIQUE),
    ]
    bad = validator.verify_chain(chain_without_eloq, human_facing=True, mesh_has_eloquence=True, trials=50)
    assert bad.valid is False
    assert bad.eloquence_gate_ok is False
    assert "missing_terminal_eloquence_for_human_or_public_output" in bad.violations


def test_four_modality_generic_workflows() -> None:
    assert len(list_workflows()) == 16
    for mod in PathModality:
        assert len(list_workflows(mod.value)) == 4
    recs = recommend_workflows("Write public research manuscript for humans", limit=3)
    assert len(recs) == 3
    assert any(r["human_facing"] is True for r in recs)


def test_rust_and_python_kernel_parity() -> None:
    bridge = RustKernelBridge()
    nodes = ["a", "b", "c", "d"]
    dag = [("a", "b"), ("b", "c"), ("c", "d")]
    assert bridge.has_cycle(nodes, dag) == has_cycle_py(nodes, dag) is False
    assert bridge.toposort(nodes, dag) == toposort_py(nodes, dag) == ["a", "b", "c", "d"]

    w_edges = [("a", "b", 100), ("b", "d", 100), ("a", "c", 50), ("c", "d", 400)]
    assert (
        bridge.shortest_path(nodes, w_edges, "a", "d")
        == shortest_path_py(nodes, w_edges, "a", "d")
        == ["a", "b", "d"]
    )

    states = ["s0", "s1", "done"]
    trans = [("s0", "s1"), ("s1", "done")]
    r_res = bridge.fuzz_fsm(states, "s0", ["done"], trans, trials=100, seed=7)
    p_res = fuzz_fsm_py(states, "s0", ["done"], trans, trials=100, seed=7)
    assert r_res["valid"] == p_res["valid"] is True
    assert r_res["passed_trials"] == p_res["passed_trials"] == 100


def test_cwe79_mermaid_and_cwe117_telemetry() -> None:
    mesh = SkillMesh()
    n1 = SkillNode(skill_id="xss-check", description="Test", phase=SkillPhase.EXECUTE)
    n2 = SkillNode(skill_id="safe-critic", description="Audit", phase=SkillPhase.CRITIQUE)
    mesh.add_node(n1)
    mesh.add_node(n2)
    mesh.add_edge(SkillEdge(source="xss-check", target="safe-critic", kind=EdgeKind.CRITIQUES))
    mmd = mesh.to_mermaid([n1, n2])
    assert "<script>" not in mmd
    assert "flowchart LR" in mmd
    assert "[" not in sanitize_token("bad[signal]\n\t●◈")
