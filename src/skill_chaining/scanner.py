"""Universal SKILL.md and packs.yaml scanner with connected any-to-any mesh synthesis."""

from __future__ import annotations

import importlib
import os
import re
from pathlib import Path
from typing import Any

from .models import (
    PHASE_ORDER,
    EdgeKind,
    SkillEdge,
    SkillNode,
    SkillPhase,
    is_eloquence_or_comm_skill,
)

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)
_ROUTING_FENCE_RE = re.compile(r"```ya?ml\s*\n(routing:.*?)```", re.DOTALL | re.IGNORECASE)
_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")

_CRITIQUE_KEYWORDS = (
    "review",
    "audit",
    "critic",
    "skeptic",
    "arbiter",
    "eval",
    "qa",
    "bug",
    "security",
    "scan",
    "lint",
    "guard",
    "spector",
)
_VERIFY_KEYWORDS = (
    "test",
    "tdd",
    "verify",
    "fuzz",
    "check",
    "prove",
    "validate",
    "benchmark",
    "e2e",
)
_DISCOVER_KEYWORDS = (
    "research",
    "search",
    "scout",
    "find",
    "doc",
    "palace",
    "scrape",
    "corpus",
    "memory",
    "index",
)
_PLAN_KEYWORDS = (
    "plan",
    "architect",
    "design",
    "spec",
    "brainstorm",
    "grill",
    "sdd",
    "workflow",
    "orchestrat",
    "strategy",
    "cascade",
)
_SYNTHESIZE_KEYWORDS = (
    "export",
    "report",
    "changelog",
    "handoff",
    "summary",
    "publish",
    "pr-",
    "create-pr",
    "maintain",
    "learn",
    "measure",
)
_MUTATION_KEYWORDS = (
    "release",
    "publish",
    "deploy",
    "push",
    "tag",
    "delete",
    "install",
    "migrate",
    "refactor",
    "scaffold",
    "create-",
    "write-",
)


def _safe_yaml_load(text: str) -> dict[str, Any]:
    """Parse YAML via PyYAML if installed, else deterministic stdlib subset parser."""
    try:
        yaml_mod = importlib.import_module("yaml")

        loaded = yaml_mod.safe_load(text)
        return loaded if isinstance(loaded, dict) else {}
    except Exception:
        return _parse_simple_yaml_dict(text)


def _strip_quotes(val: str) -> str:
    v = val.strip()
    if len(v) >= 2 and ((v[0] == '"' and v[-1] == '"') or (v[0] == "'" and v[-1] == "'")):
        return v[1:-1]
    return v


def _parse_inline_list(raw: str) -> list[str]:
    inner = raw.strip()[1:-1].strip()
    if not inner:
        return []
    return [_strip_quotes(p) for p in inner.split(",") if p.strip()]


def _parse_simple_yaml_dict(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    current_key: str | None = None
    nested_key: str | None = None
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip())
        stripped = raw_line.strip()
        if stripped.startswith("- "):
            item = _strip_quotes(stripped[2:])
            if nested_key and current_key and isinstance(result.get(current_key), dict):
                sub = result[current_key].setdefault(nested_key, [])
                if isinstance(sub, list):
                    sub.append(item)
            elif current_key:
                lst = result.setdefault(current_key, [])
                if isinstance(lst, list):
                    lst.append(item)
            continue
        if ":" not in stripped:
            continue
        key, rest = stripped.split(":", 1)
        key = key.strip()
        val = rest.strip()
        if indent == 0:
            nested_key = None
            current_key = key
            if not val:
                result[key] = {}
            elif val.startswith("[") and val.endswith("]"):
                result[key] = _parse_inline_list(val)
            else:
                result[key] = _strip_quotes(val)
        elif current_key:
            parent = result.get(current_key)
            if not isinstance(parent, dict):
                parent = {}
                result[current_key] = parent
            nested_key = key
            if not val:
                parent[key] = []
            elif val.startswith("[") and val.endswith("]"):
                parent[key] = _parse_inline_list(val)
            else:
                parent[key] = _strip_quotes(val)
    return result


def parse_packs_yaml(packs_path: Path | None) -> dict[str, list[str]]:
    """Map skill_id -> list of pack topic names from packs.yaml."""
    skill_to_packs: dict[str, list[str]] = {}
    if packs_path is None or not packs_path.is_file():
        return skill_to_packs
    data = _safe_yaml_load(packs_path.read_text(encoding="utf-8", errors="replace"))
    packs = data.get("packs")
    if not isinstance(packs, list):
        return skill_to_packs
    for entry in packs:
        if not isinstance(entry, dict):
            continue
        topic = str(entry.get("topic") or "").strip()
        skills = entry.get("skills")
        if not topic or not isinstance(skills, list):
            continue
        for sk in skills:
            sk_id = str(sk).strip()
            if sk_id:
                skill_to_packs.setdefault(sk_id, []).append(topic)
    return skill_to_packs


def _coerce_str_tuple(raw: Any) -> tuple[str, ...]:
    if isinstance(raw, str):
        return tuple(x.strip() for x in raw.split(",") if x.strip())
    if isinstance(raw, list):
        return tuple(str(x).strip() for x in raw if str(x).strip())
    return ()


def infer_phase(skill_id: str, description: str, tags: tuple[str, ...]) -> SkillPhase:
    """Classify a skill into a canonical SkillPhase from id/tags/description."""
    blob = f"{skill_id} {' '.join(tags)} {description[:180]}".lower()
    if any(k in blob for k in _VERIFY_KEYWORDS):
        return SkillPhase.VERIFY
    if any(k in blob for k in _CRITIQUE_KEYWORDS):
        return SkillPhase.CRITIQUE
    if any(k in blob for k in _DISCOVER_KEYWORDS):
        return SkillPhase.DISCOVER
    if any(k in blob for k in _PLAN_KEYWORDS):
        return SkillPhase.PLAN
    if any(k in blob for k in _SYNTHESIZE_KEYWORDS):
        return SkillPhase.SYNTHESIZE
    return SkillPhase.EXECUTE


def infer_category(skill_id: str, ccm_layer: str, tags: tuple[str, ...]) -> str:
    """Determine normalized skill category."""
    blob = f"{skill_id} {ccm_layer} {' '.join(tags)}".lower()
    for cat, kws in (
        ("communication", ("eloquence", "writing", "prose", "plain-language", "rhetoric", "copywriting")),
        ("security", ("security", "owasp", "threat", "secret", "audit", "cwe", "scanner")),
        ("testing", ("test", "tdd", "fuzz", "pytest", "e2e", "eval", "qa")),
        ("research", ("research", "search", "scout", "rag", "palace", "corpus")),
        ("orchestration", ("swarm", "team", "workflow", "chain", "parallel", "orchestrat")),
        ("architecture", ("architect", "sdd", "spec", "plan", "design", "rust", "python")),
        ("quality", ("quality", "iso", "lean", "spc", "fmea", "qualitas")),
    ):
        if any(k in blob for k in kws):
            return cat
    return ccm_layer.lower() if ccm_layer else "general"


def scan_skills_directory(
    skills_dir: Path,
    *,
    packs_file: Path | None = None,
) -> tuple[list[SkillNode], list[SkillEdge]]:
    """Scan all `*/SKILL.md` modules (including symlinked skills) and synthesize a connected mesh."""
    if not skills_dir.is_dir():
        return [], []

    skill_to_packs = parse_packs_yaml(packs_file)
    nodes: list[SkillNode] = []
    seen_realpaths: set[str] = set()
    seen_ids: set[str] = set()

    for entry in sorted(skills_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_dir():
            continue
        skill_md = entry / "SKILL.md"
        if not skill_md.is_file():
            continue
        real_md = os.path.realpath(skill_md)
        is_sym = entry.is_symlink() or skill_md.is_symlink()
        if real_md in seen_realpaths and entry.name in seen_ids:
            continue
        seen_realpaths.add(real_md)

        text = skill_md.read_text(encoding="utf-8", errors="replace")
        fm_match = _FRONTMATTER_RE.match(text)
        fm: dict[str, Any] = _safe_yaml_load(fm_match.group(1)) if fm_match else {}

        skill_id = str(fm.get("name") or entry.name).strip() or entry.name
        if skill_id in seen_ids:
            skill_id = entry.name
        if skill_id in seen_ids:
            continue
        seen_ids.add(skill_id)

        description = str(fm.get("description") or f"Skill {skill_id}").strip()
        tags = _coerce_str_tuple(fm.get("tags"))
        meta = fm.get("metadata") if isinstance(fm.get("metadata"), dict) else {}
        triggers = _coerce_str_tuple(meta.get("triggers")) if isinstance(meta, dict) else ()
        ccm_layer = str(fm.get("ccm_layer") or fm.get("category") or "").strip()

        routing_complements: list[str] = []
        routing_when: list[str] = list(triggers)
        rm = _ROUTING_FENCE_RE.search(text)
        if rm:
            rdata = _safe_yaml_load(rm.group(1))
            routing = rdata.get("routing") if isinstance(rdata.get("routing"), dict) else {}
            if isinstance(routing, dict):
                routing_when.extend(_coerce_str_tuple(routing.get("when")))
                routing_complements.extend(_coerce_str_tuple(routing.get("complements")))

        phase = infer_phase(skill_id, description, tags)
        category = infer_category(skill_id, ccm_layer, tags)
        mutating = any(k in skill_id.lower() for k in _MUTATION_KEYWORDS) or ("mutat" in description.lower())
        token_est = max(60, min(8000, len(text.encode("utf-8")) // 4))
        cap_gain = 2.0 if phase in {SkillPhase.VERIFY, SkillPhase.CRITIQUE, SkillPhase.PLAN} else 1.5

        nodes.append(
            SkillNode(
                skill_id=skill_id,
                description=description,
                phase=phase,
                category=category,
                tags=tuple(dict.fromkeys(tags)),
                triggers=tuple(dict.fromkeys(routing_when)),
                complements=tuple(dict.fromkeys(routing_complements)),
                packs=tuple(dict.fromkeys(skill_to_packs.get(skill_id, []))),
                mutating=mutating,
                token_cost_est=token_est,
                capability_gain=cap_gain,
                source_path=str(skill_md),
                is_symlink=is_sym,
            )
        )

    edges = synthesize_skill_edges(nodes)
    return nodes, edges


def _node_token_set(node: SkillNode) -> set[str]:
    blob = f"{node.skill_id} {node.category} {' '.join(node.tags)} {' '.join(node.triggers)} {node.description[:140]}"
    return set(_TOKEN_RE.findall(blob.lower()))


def synthesize_skill_edges(nodes: list[SkillNode]) -> list[SkillEdge]:
    """Synthesize a fully connected, zero-isolated SkillMesh across all skills."""
    if not nodes:
        return []
    by_id = {n.skill_id: n for n in nodes}
    edges: list[SkillEdge] = []
    seen: set[tuple[str, str, EdgeKind]] = set()

    def _add(u: str, v: str, kind: EdgeKind, weight: float, reason: str) -> None:
        if u == v or u not in by_id or v not in by_id:
            return
        key = (u, v, kind)
        if key not in seen:
            seen.add(key)
            edges.append(SkillEdge(source=u, target=v, kind=kind, weight=weight, reason=reason))

    # 1. Explicit routing.complements
    for n in nodes:
        for target in n.complements:
            if target in by_id:
                _add(n.skill_id, target, EdgeKind.COMPLEMENTS, 3.0, "routing.complements")

    # 2. Pack siblings (ring-linked inside each pack so every pack member connects)
    by_pack: dict[str, list[str]] = {}
    for n in nodes:
        for pk in n.packs:
            by_pack.setdefault(pk, []).append(n.skill_id)
    for pk, members in by_pack.items():
        ordered = sorted(members)
        for i in range(len(ordered) - 1):
            _add(ordered[i], ordered[i + 1], EdgeKind.PACK_SIBLING, 1.8, f"pack:{pk}")

    # 3. Adversarial Generator != Critic edges
    critics = [n for n in nodes if n.phase in {SkillPhase.CRITIQUE, SkillPhase.VERIFY}]
    for n in nodes:
        if n.phase not in {SkillPhase.EXECUTE, SkillPhase.PLAN}:
            continue
        matched = [c for c in critics if c.category == n.category][:2]
        if not matched and critics:
            matched = critics[:1]
        for c in matched:
            _add(n.skill_id, c.skill_id, EdgeKind.CRITIQUES, 2.5, f"generator_critic:{n.category}")

    # 4. Strictly forward-phase PIPES_TO edges within category (guaranteed DAG)
    by_cat: dict[str, list[SkillNode]] = {}
    for n in nodes:
        by_cat.setdefault(n.category, []).append(n)
    for cat, cat_nodes in by_cat.items():
        ordered_cat = sorted(cat_nodes, key=lambda x: (PHASE_ORDER[x.phase], x.skill_id))
        for i in range(len(ordered_cat) - 1):
            u, v = ordered_cat[i], ordered_cat[i + 1]
            if PHASE_ORDER[u.phase] <= PHASE_ORDER[v.phase]:
                _add(u.skill_id, v.skill_id, EdgeKind.PIPES_TO, 2.0, f"phase_pipe:{cat}")

    # 5. Top-2 semantic token-overlap COMPLEMENTS for every skill (ensures dense peer interconnection)
    tokens_map = {n.skill_id: _node_token_set(n) for n in nodes}
    inv_index: dict[str, list[str]] = {}
    for sid, toks in tokens_map.items():
        for t in toks:
            inv_index.setdefault(t, []).append(sid)

    for n in nodes:
        my_toks = tokens_map[n.skill_id]
        cand_counts: dict[str, int] = {}
        for t in my_toks:
            for other in inv_index.get(t, ()):
                if other != n.skill_id:
                    cand_counts[other] = cand_counts.get(other, 0) + 1
        top_peers = sorted(cand_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:2]
        for peer_id, overlap in top_peers:
            weight = min(5.0, 1.0 + overlap * 0.4)
            _add(n.skill_id, peer_id, EdgeKind.COMPLEMENTS, weight, "semantic_peer")

    # 6. Cross-category hub ring (BRIDGES_DOMAIN) so any category reaches every other category
    cat_hubs = sorted(
        (sorted(c_nodes, key=lambda x: x.skill_id)[0].skill_id, cat) for cat, c_nodes in by_cat.items()
    )
    for i in range(len(cat_hubs)):
        u_id, u_cat = cat_hubs[i]
        v_id, v_cat = cat_hubs[(i + 1) % len(cat_hubs)]
        if u_id != v_id:
            _add(u_id, v_id, EdgeKind.BRIDGES_DOMAIN, 1.6, f"bridge:{u_cat}->{v_cat}")

    # 7. POLISHES_OUTPUT edges to eloquence/communication skills for public/human delivery
    eloquence_nodes = sorted((n for n in nodes if is_eloquence_or_comm_skill(n)), key=lambda x: x.skill_id)
    if eloquence_nodes:
        primary_eloq = eloquence_nodes[0]
        for n in nodes:
            if not is_eloquence_or_comm_skill(n) and n.phase in {
                SkillPhase.EXECUTE,
                SkillPhase.VERIFY,
                SkillPhase.SYNTHESIZE,
            }:
                _add(n.skill_id, primary_eloq.skill_id, EdgeKind.POLISHES_OUTPUT, 2.2, "human_output_polish")

    # 8. Connected-component safety stitch across sorted nodes if any island remains
    sorted_ids = sorted(by_id)
    parent = {sid: sid for sid in sorted_ids}

    def _find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for e in edges:
        rx, ry = _find(e.source), _find(e.target)
        if rx != ry:
            parent[ry] = rx
    for i in range(len(sorted_ids) - 1):
        sid_u, sid_v = sorted_ids[i], sorted_ids[i + 1]
        ru, rv = _find(sid_u), _find(sid_v)
        if ru != rv:
            parent[rv] = ru
            _add(sid_u, sid_v, EdgeKind.BRIDGES_DOMAIN, 1.0, "mesh_connectivity_stitch")

    return edges
