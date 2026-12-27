"""Pure-Python Hopcroft-Karp, Konig vertex cover, DM decomposition, Hall check."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Any, Sequence

PLUGIN_ID = "superai-bipartite-match"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "hopcroft_karp",
        "description": "Compute maximum-cardinality bipartite matching via Hopcroft-Karp.",
        "input_schema": {
            "type": "object",
            "properties": {
                "left": {"type": "array"},
                "right": {"type": "array"},
                "edges": {"type": "array", "description": "List of [left_node, right_node] pairs."},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "min_vertex_cover",
        "description": "Compute Konig minimum vertex cover and maximum independent set.",
        "input_schema": {
            "type": "object",
            "properties": {
                "left": {"type": "array"},
                "right": {"type": "array"},
                "edges": {"type": "array"},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "dulmage_mendelsohn",
        "description": "Compute coarse Dulmage-Mendelsohn under/well/over-constrained decomposition.",
        "input_schema": {
            "type": "object",
            "properties": {
                "left": {"type": "array"},
                "right": {"type": "array"},
                "edges": {"type": "array"},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "hall_check",
        "description": "Check Hall's marriage condition on the left side and return violating witness.",
        "input_schema": {
            "type": "object",
            "properties": {
                "left": {"type": "array"},
                "right": {"type": "array"},
                "edges": {"type": "array"},
            },
            "required": ["edges"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_bipartite(args: dict[str, Any]) -> tuple[list[str], list[str], dict[str, list[str]], dict[str, list[str]]]:
    raw_edges = args.get("edges")
    if not isinstance(raw_edges, list):
        raise ValueError("edges must be a list of [left, right] pairs")
    left_set: set[str] = {str(x) for x in args.get("left", [])}
    right_set: set[str] = {str(x) for x in args.get("right", [])}
    edges: list[tuple[str, str]] = []
    for idx, pair in enumerate(raw_edges):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError(f"edges[{idx}] must be [left_node, right_node]")
        u, v = str(pair[0]), str(pair[1])
        left_set.add(u)
        right_set.add(v)
        edges.append((u, v))

    left = sorted(left_set)
    right = sorted(right_set)
    adj_l: dict[str, set[str]] = {u: set() for u in left}
    adj_r: dict[str, set[str]] = {v: set() for v in right}
    for u, v in edges:
        adj_l[u].add(v)
        adj_r[v].add(u)
    return left, right, {u: sorted(vs) for u, vs in adj_l.items()}, {v: sorted(us) for v, us in adj_r.items()}


def _hopcroft_karp(
    left: list[str], right: list[str], adj_l: dict[str, list[str]]
) -> tuple[dict[str, str], dict[str, str], int]:
    pair_u: dict[str, str | None] = {u: None for u in left}
    pair_v: dict[str, str | None] = {v: None for v in right}
    dist: dict[str, int] = {}
    inf = 10**9
    phases = 0

    def _bfs() -> bool:
        q: deque[str] = deque()
        found_aug = False
        for u in left:
            if pair_u[u] is None:
                dist[u] = 0
                q.append(u)
            else:
                dist[u] = inf
        while q:
            u = q.popleft()
            for v in adj_l[u]:
                mu = pair_v[v]
                if mu is None:
                    found_aug = True
                elif dist[mu] == inf:
                    dist[mu] = dist[u] + 1
                    q.append(mu)
        return found_aug

    def _dfs(u: str) -> bool:
        for v in adj_l[u]:
            mu = pair_v[v]
            if mu is None or (dist[mu] == dist[u] + 1 and _dfs(mu)):
                pair_u[u] = v
                pair_v[v] = u
                return True
        dist[u] = inf
        return False

    while _bfs():
        phases += 1
        for u in left:
            if pair_u[u] is None:
                _dfs(u)

    m_u = {u: v for u, v in pair_u.items() if v is not None}
    m_v = {v: u for v, u in pair_v.items() if u is not None}
    return m_u, m_v, phases


def _alt_reachable_from_unmatched_left(
    left: list[str], adj_l: dict[str, list[str]], pair_u: dict[str, str], pair_v: dict[str, str]
) -> tuple[set[str], set[str]]:
    vis_l: set[str] = set()
    vis_r: set[str] = set()
    q: deque[str] = deque()
    for u in left:
        if u not in pair_u:
            vis_l.add(u)
            q.append(u)
    while q:
        u = q.popleft()
        for v in adj_l[u]:
            if v in vis_r:
                continue
            if pair_u.get(u) == v:
                continue
            vis_r.add(v)
            mu = pair_v.get(v)
            if mu is not None and mu not in vis_l:
                vis_l.add(mu)
                q.append(mu)
    return vis_l, vis_r


def _alt_reachable_from_unmatched_right(
    right: list[str], adj_r: dict[str, list[str]], pair_u: dict[str, str], pair_v: dict[str, str]
) -> tuple[set[str], set[str]]:
    vis_l: set[str] = set()
    vis_r: set[str] = set()
    q: deque[str] = deque()
    for v in right:
        if v not in pair_v:
            vis_r.add(v)
            q.append(v)
    while q:
        v = q.popleft()
        for u in adj_r[v]:
            if u in vis_l:
                continue
            if pair_v.get(v) == u:
                continue
            vis_l.add(u)
            mv = pair_u.get(u)
            if mv is not None and mv not in vis_r:
                vis_r.add(mv)
                q.append(mv)
    return vis_l, vis_r


def _tool_hopcroft_karp(args: dict[str, Any]) -> dict[str, Any]:
    left, right, adj_l, _ = _parse_bipartite(args)
    m_u, m_v, phases = _hopcroft_karp(left, right, adj_l)
    pairs = [[u, m_u[u]] for u in sorted(m_u)]
    unmatched_l = [u for u in left if u not in m_u]
    unmatched_r = [v for v in right if v not in m_v]
    return {
        "left_count": len(left),
        "right_count": len(right),
        "matching_size": len(pairs),
        "bfs_phases": phases,
        "left_saturated": len(unmatched_l) == 0,
        "right_saturated": len(unmatched_r) == 0,
        "is_perfect": len(unmatched_l) == 0 and len(unmatched_r) == 0,
        "matching": pairs,
        "unmatched_left": unmatched_l,
        "unmatched_right": unmatched_r,
    }


def _tool_min_vertex_cover(args: dict[str, Any]) -> dict[str, Any]:
    left, right, adj_l, _ = _parse_bipartite(args)
    m_u, m_v, _ = _hopcroft_karp(left, right, adj_l)
    vis_l, vis_r = _alt_reachable_from_unmatched_left(left, adj_l, m_u, m_v)
    # Konig's theorem: C = (L \ vis_l) U (R & vis_r)
    cover_l = sorted(u for u in left if u not in vis_l)
    cover_r = sorted(v for v in right if v in vis_r)
    indep_l = sorted(vis_l)
    indep_r = sorted(v for v in right if v not in vis_r)

    # Verify all edges are covered
    c_l_set, c_r_set = set(cover_l), set(cover_r)
    covered_all = all((u in c_l_set or v in c_r_set) for u in left for v in adj_l[u])
    return {
        "matching_size": len(m_u),
        "cover_size": len(cover_l) + len(cover_r),
        "konig_verified": covered_all and (len(cover_l) + len(cover_r) == len(m_u)),
        "cover_left": cover_l,
        "cover_right": cover_r,
        "independent_set_size": len(indep_l) + len(indep_r),
        "independent_left": indep_l,
        "independent_right": indep_r,
    }


def _tool_dm(args: dict[str, Any]) -> dict[str, Any]:
    left, right, adj_l, adj_r = _parse_bipartite(args)
    m_u, m_v, _ = _hopcroft_karp(left, right, adj_l)
    over_l, over_r = _alt_reachable_from_unmatched_left(left, adj_l, m_u, m_v)
    under_l, under_r = _alt_reachable_from_unmatched_right(right, adj_r, m_u, m_v)
    well_l = sorted(set(left) - over_l - under_l)
    well_r = sorted(set(right) - over_r - under_r)
    return {
        "matching_size": len(m_u),
        "under_constrained": {"left": sorted(under_l), "right": sorted(under_r)},
        "well_constrained": {"left": well_l, "right": well_r},
        "over_constrained": {"left": sorted(over_l), "right": sorted(over_r)},
    }


def _tool_hall(args: dict[str, Any]) -> dict[str, Any]:
    left, right, adj_l, _ = _parse_bipartite(args)
    m_u, m_v, _ = _hopcroft_karp(left, right, adj_l)
    if len(m_u) == len(left):
        return {
            "hall_satisfied": True,
            "deficit": 0,
            "matching_size": len(m_u),
            "violating_subset": [],
            "neighbors": [],
        }
    vis_l, vis_r = _alt_reachable_from_unmatched_left(left, adj_l, m_u, m_v)
    neighbors = sorted(vis_r)
    return {
        "hall_satisfied": False,
        "deficit": len(vis_l) - len(neighbors),
        "matching_size": len(m_u),
        "violating_subset": sorted(vis_l),
        "neighbors": neighbors,
        "verified_violation": len(neighbors) < len(vis_l),
    }


_DISPATCH = {
    "hopcroft_karp": _tool_hopcroft_karp,
    "min_vertex_cover": _tool_min_vertex_cover,
    "dulmage_mendelsohn": _tool_dm,
    "hall_check": _tool_hall,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="bipartite_match")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
