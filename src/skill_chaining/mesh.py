"""Connected any-to-any SkillMesh topology, pathfinding, cycle guard, and Mermaid export."""

from __future__ import annotations

import html
import re
from collections import deque
from typing import Any

from .models import PHASE_ORDER, EdgeKind, SkillEdge, SkillNode, SkillPhase
from .rust_core import RustKernelBridge

_MERMAID_ID_RE = re.compile(r"[^A-Za-z0-9_]")
_BIDIRECTIONAL_KINDS = frozenset({EdgeKind.COMPLEMENTS, EdgeKind.PACK_SIBLING, EdgeKind.BRIDGES_DOMAIN})


class SkillMesh:
    """Directed & interconnected skill mesh backed by Rust/Python cycle and Dijkstra kernels."""

    def __init__(self, kernel: RustKernelBridge | None = None) -> None:
        self.kernel = kernel or RustKernelBridge()
        self.nodes: dict[str, SkillNode] = {}
        self.edges: list[SkillEdge] = []

    def add_node(self, node: SkillNode) -> None:
        self.nodes[node.skill_id] = node

    def add_edge(self, edge: SkillEdge) -> None:
        if edge.source == edge.target:
            return
        self.edges.append(edge)

    def _pipeline_edge_pairs(self) -> list[tuple[str, str]]:
        return [(e.source, e.target) for e in self.edges if e.kind == EdgeKind.PIPES_TO]

    def has_cycle(self) -> bool:
        """Check whether the directional PIPES_TO pipeline subgraph contains a cycle."""
        return self.kernel.has_cycle(sorted(self.nodes), self._pipeline_edge_pairs())

    def topological_order(self) -> list[str] | None:
        return self.kernel.toposort(sorted(self.nodes), self._pipeline_edge_pairs())

    def ensure_connected_mesh(self) -> int:
        """Stitch any disconnected components into one connected mesh; returns added edge count."""
        sorted_ids = sorted(self.nodes)
        if len(sorted_ids) <= 1:
            return 0
        parent = {sid: sid for sid in sorted_ids}

        def _find(x: str) -> str:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for e in self.edges:
            if e.source in parent and e.target in parent:
                rx, ry = _find(e.source), _find(e.target)
                if rx != ry:
                    parent[ry] = rx
        added = 0
        for i in range(len(sorted_ids) - 1):
            u, v = sorted_ids[i], sorted_ids[i + 1]
            ru, rv = _find(u), _find(v)
            if ru != rv:
                parent[rv] = ru
                self.edges.append(
                    SkillEdge(
                        source=u, target=v, kind=EdgeKind.BRIDGES_DOMAIN, weight=1.0, reason="mesh_stitch"
                    )
                )
                added += 1
        return added

    def connected_components(self) -> list[list[str]]:
        """Compute weakly-connected skill components across the full SkillMesh."""
        adj: dict[str, set[str]] = {sid: set() for sid in self.nodes}
        for e in self.edges:
            if e.source in adj and e.target in adj:
                adj[e.source].add(e.target)
                adj[e.target].add(e.source)
        seen: set[str] = set()
        comps: list[list[str]] = []
        for sid in sorted(self.nodes):
            if sid in seen:
                continue
            comp: list[str] = []
            q: deque[str] = deque([sid])
            seen.add(sid)
            while q:
                cur = q.popleft()
                comp.append(cur)
                for nxt in sorted(adj[cur]):
                    if nxt not in seen:
                        seen.add(nxt)
                        q.append(nxt)
            comps.append(comp)
        return comps

    def isolated_skills(self) -> list[str]:
        """Return skills with zero incident edges."""
        deg: dict[str, int] = {sid: 0 for sid in self.nodes}
        for e in self.edges:
            if e.source in deg:
                deg[e.source] += 1
            if e.target in deg:
                deg[e.target] += 1
        return [sid for sid, d in sorted(deg.items()) if d == 0]

    def connectivity_report(self) -> dict[str, Any]:
        """Return mesh interconnectedness diagnostics (components, min/avg degree, edge types)."""
        deg: dict[str, int] = {sid: 0 for sid in self.nodes}
        by_kind: dict[str, int] = {}
        for e in self.edges:
            by_kind[e.kind.value] = by_kind.get(e.kind.value, 0) + 1
            if e.source in deg:
                deg[e.source] += 1
            if e.target in deg:
                deg[e.target] += 1
        comps = self.connected_components()
        degrees = list(deg.values())
        return {
            "total_skills": len(self.nodes),
            "total_edges": len(self.edges),
            "connected_components": len(comps),
            "isolated_count": sum(1 for d in degrees if d == 0),
            "min_degree": min(degrees) if degrees else 0,
            "avg_degree": round(sum(degrees) / len(degrees), 2) if degrees else 0.0,
            "pipeline_acyclic": not self.has_cycle(),
            "by_edge_kind": by_kind,
        }

    def _weighted_mesh_edges(
        self, *, penalty_edges: set[tuple[str, str]] | None = None
    ) -> list[tuple[str, str, int]]:
        weighted: list[tuple[str, str, int]] = []
        pen = penalty_edges or set()
        for e in self.edges:
            base_cost = max(10, int(1000.0 / max(0.25, e.weight)))
            u, v = e.source, e.target
            c_uv = base_cost * 8 if (u, v) in pen else base_cost
            weighted.append((u, v, c_uv))
            if e.kind in _BIDIRECTIONAL_KINDS:
                c_vu = base_cost * 8 if (v, u) in pen else base_cost
                weighted.append((v, u, c_vu))
        return weighted

    def find_path(self, source_id: str, target_id: str) -> list[str]:
        """Find minimum-cost multi-hop skill path via Rust/Python Dijkstra."""
        path = self.kernel.shortest_path(
            sorted(self.nodes), self._weighted_mesh_edges(), source_id, target_id
        )
        return path or []

    def alternative_paths(self, source_id: str, target_id: str, *, k: int = 3) -> list[list[str]]:
        """Find up to k distinct multi-hop paths between two skills."""
        paths: list[list[str]] = []
        penalties: set[tuple[str, str]] = set()
        for _ in range(max(1, k)):
            p = self.kernel.shortest_path(
                sorted(self.nodes),
                self._weighted_mesh_edges(penalty_edges=penalties),
                source_id,
                target_id,
            )
            if not p:
                break
            if p not in paths:
                paths.append(p)
            for i in range(len(p) - 1):
                penalties.add((p[i], p[i + 1]))
        return paths

    def neighbors(self, skill_id: str, *, hops: int = 2) -> dict[str, Any]:
        """Return multi-hop interconnected skill neighborhood around skill_id."""
        if skill_id not in self.nodes:
            return {"skill_id": skill_id, "hops": hops, "levels": {}, "total_reachable": 0}
        adj: dict[str, set[str]] = {sid: set() for sid in self.nodes}
        for e in self.edges:
            if e.source in adj and e.target in adj:
                adj[e.source].add(e.target)
                adj[e.target].add(e.source)
        visited: set[str] = {skill_id}
        frontier = {skill_id}
        levels: dict[str, list[str]] = {}
        for h in range(1, max(1, hops) + 1):
            nxt_level: set[str] = set()
            for cur in frontier:
                for nb in adj.get(cur, ()):
                    if nb not in visited:
                        visited.add(nb)
                        nxt_level.add(nb)
            if not nxt_level:
                break
            levels[str(h)] = sorted(nxt_level)
            frontier = nxt_level
        return {
            "skill_id": skill_id,
            "hops": hops,
            "levels": levels,
            "total_reachable": len(visited) - 1,
        }

    def friends(self, skill_id: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for e in self.edges:
            if e.kind in {
                EdgeKind.COMPLEMENTS,
                EdgeKind.PACK_SIBLING,
                EdgeKind.PIPES_TO,
                EdgeKind.BRIDGES_DOMAIN,
                EdgeKind.POLISHES_OUTPUT,
            }:
                if e.source == skill_id:
                    out.append(
                        {"skill_id": e.target, "kind": e.kind.value, "weight": e.weight, "reason": e.reason}
                    )
                elif e.target == skill_id and e.kind in _BIDIRECTIONAL_KINDS:
                    out.append(
                        {"skill_id": e.source, "kind": e.kind.value, "weight": e.weight, "reason": e.reason}
                    )
        out.sort(key=lambda x: (-float(x["weight"]), str(x["skill_id"])))
        return out

    def opponents(self, skill_id: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for e in self.edges:
            if e.kind == EdgeKind.CRITIQUES:
                if e.source == skill_id:
                    out.append(
                        {"skill_id": e.target, "kind": e.kind.value, "weight": e.weight, "reason": e.reason}
                    )
                elif e.target == skill_id:
                    out.append(
                        {"skill_id": e.source, "kind": e.kind.value, "weight": e.weight, "reason": e.reason}
                    )
        out.sort(key=lambda x: (-float(x["weight"]), str(x["skill_id"])))
        return out

    def search(self, query: str, *, limit: int = 12) -> list[SkillNode]:
        terms = [t.lower() for t in re.findall(r"[A-Za-z0-9_-]{2,}", query)]
        if not terms:
            return sorted(self.nodes.values(), key=lambda n: (PHASE_ORDER[n.phase], n.skill_id))[:limit]
        scored: list[tuple[float, SkillNode]] = []
        for node in self.nodes.values():
            score = 0.0
            id_low = node.skill_id.lower()
            desc_low = node.description.lower()
            tags_low = " ".join(node.tags).lower()
            trig_low = " ".join(node.triggers).lower()
            for term in terms:
                if term in id_low:
                    score += 5.0
                if term in trig_low:
                    score += 3.5
                if term in tags_low:
                    score += 2.5
                if term in desc_low:
                    score += 1.5
            if score > 0.0:
                scored.append((score, node))
        scored.sort(key=lambda item: (-item[0], item[1].skill_id))
        return [n for _, n in scored[:limit]]

    def to_mermaid(self, chain: list[SkillNode]) -> str:
        """Render an HTML-escaped Mermaid flowchart (CWE-79 safe)."""
        lines = ["flowchart LR"]
        for i, node in enumerate(chain):
            nid = _MERMAID_ID_RE.sub("_", node.skill_id)
            label = html.escape(f"{node.skill_id} ({node.phase.value})", quote=True)
            lines.append(f'    {nid}["{label}"]')
            if i + 1 < len(chain):
                nxt_id = _MERMAID_ID_RE.sub("_", chain[i + 1].skill_id)
                lines.append(f"    {nid} --> {nxt_id}")
        return "\n".join(lines)

    def summary(self) -> dict[str, Any]:
        by_phase: dict[str, int] = {p.value: 0 for p in SkillPhase}
        by_cat: dict[str, int] = {}
        for n in self.nodes.values():
            by_phase[n.phase.value] = by_phase.get(n.phase.value, 0) + 1
            by_cat[n.category] = by_cat.get(n.category, 0) + 1
        conn = self.connectivity_report()
        return {
            "total_skills": conn["total_skills"],
            "total_edges": conn["total_edges"],
            "connected_components": conn["connected_components"],
            "isolated_count": conn["isolated_count"],
            "avg_degree": conn["avg_degree"],
            "by_phase": {k: v for k, v in by_phase.items() if v > 0},
            "by_category": dict(sorted(by_cat.items(), key=lambda kv: (-kv[1], kv[0]))),
            "rust_available": self.kernel.rust_available,
        }
