"""Quickstart example for skill-chaining."""

from pathlib import Path
from tempfile import TemporaryDirectory

from skill_chaining import SkillChainOrchestrator


def main() -> None:
    with TemporaryDirectory() as tmp:
        sdir = Path(tmp) / "skills"
        for name, desc in [
            ("code-research", "Search documentation and codebases."),
            ("sdd-planning", "Design specs and architecture."),
            ("python-patcher", "Implement Python modules."),
            ("security-reviewer", "Audit security vulnerabilities."),
            ("tdd-verifier", "Test and verify invariants."),
        ]:
            d = sdir / name
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\n", encoding="utf-8")
        orch = SkillChainOrchestrator.from_directory(sdir)
        res = orch.run("Audit security and implement patch", intent="implementation")
        print(res.status, res.chain_length, res.synthesis)


if __name__ == "__main__":
    main()
