"""Real-world pipeline example with MUTATION_GATE and FTS5 persistence."""

from pathlib import Path
from tempfile import TemporaryDirectory

from skill_chaining import SkillChainOrchestrator


def main() -> None:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        sdir = root / "skills"
        for name, desc in [
            ("release-deploy", "Publish and tag release packages."),
            ("critic-audit", "Review release safety."),
            ("test-verify", "Verify test suites pass."),
        ]:
            d = sdir / name
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\n", encoding="utf-8")
        orch = SkillChainOrchestrator.from_directory(sdir, db_path=root / "mesh.db")
        blocked = orch.run("Publish release", intent="release", allow_mutation=False)
        allowed = orch.run("Publish release", intent="release", allow_mutation=True)
        print("blocked:", blocked.status, "allowed:", allowed.status)


if __name__ == "__main__":
    main()
