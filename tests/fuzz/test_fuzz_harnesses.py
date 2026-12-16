"""Fuzz and adversarial input resilience tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from skill_chaining.models import validate_identifier, validate_query, validate_weight
from skill_chaining.scanner import scan_skills_directory


def test_malformed_inputs_and_skill_files(tmp_path: Path) -> None:
    for bad_id in ("", "   ", "bad\x00id", "a" * 129, "bad\nctrl"):
        with pytest.raises(ValueError):
            validate_identifier(bad_id)

    for bad_q in ("", "q\x00", "x" * 70000):
        with pytest.raises(ValueError):
            validate_query(bad_q)

    for bad_w in (-0.1, 100.1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            validate_weight(bad_w)

    sdir = tmp_path / "skills"
    weird = sdir / "weird-skill"
    weird.mkdir(parents=True)
    (weird / "SKILL.md").write_text("---\n: broken yaml [[[\n---\nBody text", encoding="utf-8")
    nodes, _ = scan_skills_directory(sdir)
    assert len(nodes) == 1
    assert nodes[0].skill_id == "weird-skill"
