"""Integration tests for skill-chain CLI, connected mesh, workflows, and stdio MCP server."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from skill_chaining.cli import main as cli_main


def _build_fixture_skills(base: Path) -> Path:
    sdir = base / "skills"
    for name, desc in [
        ("repo-scout", "Search and discover repository files."),
        ("spec-planner", "Create architecture spec and plan."),
        ("code-builder", "Implement Python features."),
        ("security-auditor", "Critique and audit vulnerabilities."),
        ("pytest-verifier", "Verify unit and integration tests."),
        ("eloquence-editor", "Eloquence plain language human prose polishing."),
    ]:
        d = sdir / name
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\n", encoding="utf-8")
    return sdir


def test_cli_end_to_end(tmp_path: Path) -> None:
    sdir = _build_fixture_skills(tmp_path)
    db = tmp_path / "mesh.db"
    assert cli_main(["--skills-dir", str(sdir), "--db-path", str(db), "init"]) == 0
    assert cli_main(["--skills-dir", str(sdir), "--db-path", str(db), "mesh-check"]) == 0
    assert (
        cli_main(["--skills-dir", str(sdir), "--db-path", str(db), "path", "repo-scout", "eloquence-editor"])
        == 0
    )
    assert (
        cli_main(["--skills-dir", str(sdir), "--db-path", str(db), "workflows", "--modality", "universal"])
        == 0
    )
    assert (
        cli_main(["--skills-dir", str(sdir), "--db-path", str(db), "recommend", "public documentation"]) == 0
    )
    assert (
        cli_main(["--skills-dir", str(sdir), "--db-path", str(db), "run", "Send public report", "--public"])
        == 0
    )
    assert cli_main(["--skills-dir", str(sdir), "--db-path", str(db), "benchmark"]) == 0


def test_mcp_stdio_handshake_and_7_tools(tmp_path: Path) -> None:
    sdir = _build_fixture_skills(tmp_path)
    reqs = (
        "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {
                            "name": "skill_chain_path",
                            "arguments": {"source_skill": "repo-scout", "target_skill": "eloquence-editor"},
                        },
                    }
                ),
            ]
        )
        + "\n"
    )
    proc = subprocess.run(
        [sys.executable, "-m", "skill_chaining.mcp", "--skills-dir", str(sdir)],
        input=reqs,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
    assert len(lines) == 3
    assert len(lines[1]["result"]["tools"]) == 7
    path_payload = json.loads(lines[2]["result"]["content"][0]["text"])
    assert path_payload["found"] is True
