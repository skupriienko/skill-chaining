"""Hardened SQLite FTS5 store for indexed skills and relationships."""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from .models import EdgeKind, SkillEdge, SkillNode, SkillPhase

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS skills (
    skill_id TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    phase TEXT NOT NULL,
    category TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    triggers_json TEXT NOT NULL,
    packs_json TEXT NOT NULL,
    mutating INTEGER NOT NULL,
    token_cost_est INTEGER NOT NULL,
    capability_gain REAL NOT NULL,
    source_path TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS skills_fts USING fts5(
    skill_id,
    description,
    tags,
    triggers,
    category,
    packs
);

CREATE TABLE IF NOT EXISTS skill_edges (
    source TEXT NOT NULL,
    target TEXT NOT NULL,
    kind TEXT NOT NULL,
    weight REAL NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY (source, target, kind),
    FOREIGN KEY (source) REFERENCES skills(skill_id) ON DELETE CASCADE,
    FOREIGN KEY (target) REFERENCES skills(skill_id) ON DELETE CASCADE
);
"""


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(db_path.parent, 0o700)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    with contextlib.suppress(OSError):
        os.chmod(db_path, 0o600)
    return conn


class SkillDatabase:
    """Thread-safe FTS5 + relational persistence for SkillMesh."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        with closing(_connect(self.db_path)) as conn:
            conn.executescript(_SCHEMA_SQL)
            conn.commit()

    def upsert_all(self, nodes: list[SkillNode], edges: list[SkillEdge]) -> None:
        with closing(_connect(self.db_path)) as conn:
            conn.execute("DELETE FROM skill_edges;")
            conn.execute("DELETE FROM skills_fts;")
            conn.execute("DELETE FROM skills;")
            for n in nodes:
                conn.execute(
                    "INSERT INTO skills VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        n.skill_id,
                        n.description,
                        n.phase.value,
                        n.category,
                        json.dumps(list(n.tags)),
                        json.dumps(list(n.triggers)),
                        json.dumps(list(n.packs)),
                        1 if n.mutating else 0,
                        n.token_cost_est,
                        n.capability_gain,
                        n.source_path,
                    ),
                )
                conn.execute(
                    "INSERT INTO skills_fts VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        n.skill_id,
                        n.description,
                        " ".join(n.tags),
                        " ".join(n.triggers),
                        n.category,
                        " ".join(n.packs),
                    ),
                )
            for e in edges:
                conn.execute(
                    "INSERT OR IGNORE INTO skill_edges VALUES (?, ?, ?, ?, ?)",
                    (e.source, e.target, e.kind.value, e.weight, e.reason),
                )
            conn.commit()

    def search_fts(self, query: str, *, limit: int = 12) -> list[str]:
        tokens = ["".join(ch for ch in tok if ch.isalnum() or ch in "-_") for tok in query.split()]
        clean = [t for t in tokens if len(t) >= 2]
        if not clean:
            return []
        fts_expr = " OR ".join(f'"{t}"*' for t in clean[:8])
        with closing(_connect(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT skill_id FROM skills_fts WHERE skills_fts MATCH ? ORDER BY bm25(skills_fts) LIMIT ?",
                (fts_expr, limit),
            ).fetchall()
            return [str(r["skill_id"]) for r in rows]

    def load_nodes(self) -> list[SkillNode]:
        with closing(_connect(self.db_path)) as conn:
            rows = conn.execute("SELECT * FROM skills ORDER BY skill_id").fetchall()
        out: list[SkillNode] = []
        for r in rows:
            out.append(
                SkillNode(
                    skill_id=str(r["skill_id"]),
                    description=str(r["description"]),
                    phase=SkillPhase(str(r["phase"])),
                    category=str(r["category"]),
                    tags=tuple(json.loads(str(r["tags_json"]))),
                    triggers=tuple(json.loads(str(r["triggers_json"]))),
                    packs=tuple(json.loads(str(r["packs_json"]))),
                    mutating=bool(r["mutating"]),
                    token_cost_est=int(r["token_cost_est"]),
                    capability_gain=float(r["capability_gain"]),
                    source_path=str(r["source_path"]),
                )
            )
        return out

    def load_edges(self) -> list[SkillEdge]:
        with closing(_connect(self.db_path)) as conn:
            rows = conn.execute("SELECT * FROM skill_edges").fetchall()
        return [
            SkillEdge(
                source=str(r["source"]),
                target=str(r["target"]),
                kind=EdgeKind(str(r["kind"])),
                weight=float(r["weight"]),
                reason=str(r["reason"]),
            )
            for r in rows
        ]

    def summary(self) -> dict[str, Any]:
        with closing(_connect(self.db_path)) as conn:
            total_skills = int(conn.execute("SELECT COUNT(*) FROM skills").fetchone()[0])
            total_edges = int(conn.execute("SELECT COUNT(*) FROM skill_edges").fetchone()[0])
            phase_rows = conn.execute("SELECT phase, COUNT(*) AS c FROM skills GROUP BY phase").fetchall()
        return {
            "total_skills": total_skills,
            "total_edges": total_edges,
            "by_phase": {str(r["phase"]): int(r["c"]) for r in phase_rows},
        }
