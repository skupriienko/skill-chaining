"""Benchmark and 8KB compaction example."""

from pathlib import Path
from tempfile import TemporaryDirectory

from skill_chaining import SkillChainOrchestrator


def main() -> None:
    with TemporaryDirectory() as tmp:
        sdir = Path(tmp) / "skills"
        for i in range(30):
            d = sdir / f"skill-{i:02d}"
            d.mkdir(parents=True)
            role = "review audit" if i % 5 == 0 else ("test verify" if i % 5 == 1 else "implement")
            (d / "SKILL.md").write_text(
                f"---\nname: skill-{i:02d}\ndescription: {role} helper {i}\n---\n",
                encoding="utf-8",
            )
        orch = SkillChainOrchestrator.from_directory(sdir)
        print(orch.benchmark())


if __name__ == "__main__":
    main()
