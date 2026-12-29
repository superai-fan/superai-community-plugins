"""Offline SQL VIEW/materialized-view lineage DAG builder (superai-sql-view-lineage)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-sql-view-lineage"

_CREATE_VIEW_RE = re.compile(
    r"^\s*CREATE\s+(?:OR\s+REPLACE\s+)?(?P<mat>MATERIALIZED\s+)?VIEW\s+(?:IF\s+NOT\s+EXISTS\s+)?(?P<name>[A-Za-z0-9_.\"`]+)\s+AS\s+(?P<query>.+)$",
    re.IGNORECASE | re.DOTALL,
)
_REF_RE = re.compile(r"\b(?:FROM|JOIN)\s+(?P<table>[A-Za-z0-9_.\"`]+)", re.IGNORECASE)
_CTE_RE = re.compile(r"\bWITH\s+([A-Za-z0-9_]+)\s+AS\s*\(|,\s*([A-Za-z0-9_]+)\s+AS\s*\(", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_view_lineage",
        "description": "Parse SQL VIEW DDL and return nodes, edges, depth, and hotspot flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "max_depth_warn": {"type": "integer", "default": 3},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "compute_refresh_order",
        "description": "Compute topological refresh order, parallel waves, and materialized-view SQL.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "detect_view_cycles",
        "description": "Detect direct or indirect circular dependencies among SQL views.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "trace_downstream_impact",
        "description": "Trace all downstream views transitively affected by changing a source object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "target": {"type": "string"},
            },
            "required": ["sql", "target"],
        },
    },
    {
        "name": "render_lineage_mermaid",
        "description": "Render a Mermaid flowchart LR showing tables, views, and materialized views.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
]


def _strip_comments(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    lines = []
    for line in no_block.splitlines():
        cut = line.find("--")
        lines.append(line[:cut] if cut >= 0 else line)
    return "\n".join(lines)


def _norm_ident(raw: str) -> str:
    return raw.strip().strip('"`').lower()


def _parse_views(sql: str) -> tuple[dict[str, dict[str, Any]], dict[str, set[str]], dict[str, set[str]]]:
    if not isinstance(sql, str):
        raise ValueError("sql must be a string")
    cleaned = _strip_comments(sql)
    views: dict[str, dict[str, Any]] = {}
    upstream: dict[str, set[str]] = {}
    downstream: dict[str, set[str]] = {}
    for stmt in cleaned.split(";"):
        stmt = stmt.strip()
        if not stmt:
            continue
        m = _CREATE_VIEW_RE.match(stmt)
        if not m:
            continue
        vname = _norm_ident(m.group("name"))
        is_mat = bool(m.group("mat"))
        query = m.group("query")
        ctes = {_norm_ident(g1 or g2) for g1, g2 in _CTE_RE.findall(query) if (g1 or g2)}
        refs: set[str] = set()
        for rm in _REF_RE.finditer(query):
            tbl = _norm_ident(rm.group("table"))
            if tbl.startswith("(") or tbl in ctes or tbl in {"select", "unnest", "values"}:
                continue
            refs.add(tbl)
        views[vname] = {"name": vname, "materialized": is_mat, "upstream": sorted(refs)}
        upstream[vname] = refs
        downstream.setdefault(vname, set())
        for ref in refs:
            downstream.setdefault(ref, set()).add(vname)
    return views, upstream, downstream


def _find_cycles(views: dict[str, dict[str, Any]], upstream: dict[str, set[str]]) -> list[list[str]]:
    view_names = set(views.keys())
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()

    def dfs(start: str, node: str, path: list[str], visiting: set[str]) -> None:
        for nxt in sorted(upstream.get(node, set()) & view_names):
            if nxt == start:
                ring = path + [start]
                body = ring[:-1]
                sig = tuple(min(body[k:] + body[:k] for k in range(len(body))))
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(ring)
            elif nxt not in visiting:
                visiting.add(nxt)
                path.append(nxt)
                dfs(start, nxt, path, visiting)
                path.pop()
                visiting.remove(nxt)

    for vname in sorted(view_names):
        dfs(vname, vname, [vname], {vname})
    return cycles


def _compute_depths_and_waves(
    views: dict[str, dict[str, Any]],
    upstream: dict[str, set[str]],
    downstream: dict[str, set[str]],
) -> tuple[dict[str, int], list[list[str]], list[str], bool]:
    view_names = set(views.keys())
    indeg = {v: len(upstream[v] & view_names) for v in view_names}
    queue = deque(sorted(v for v, deg in indeg.items() if deg == 0))
    waves: list[list[str]] = []
    order: list[str] = []
    depths: dict[str, int] = {}
    while queue:
        wave = list(queue)
        queue.clear()
        waves.append(wave)
        for v in wave:
            order.append(v)
            up_views = upstream[v] & view_names
            depths[v] = (max(depths.get(u, 1) for u in up_views) + 1) if up_views else 1
            for nxt in sorted(downstream.get(v, set()) & view_names):
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    queue.append(nxt)
    has_cycle = len(order) != len(view_names)
    return depths, waves, order, has_cycle


def build_view_lineage(sql: str, max_depth_warn: int = 3) -> dict[str, Any]:
    views, upstream, downstream = _parse_views(sql)
    cycles = _find_cycles(views, upstream)
    depths, _, _, _ = _compute_depths_and_waves(views, upstream, downstream)
    base_tables = sorted({ref for refs in upstream.values() for ref in refs if ref not in views})
    edges = [
        {"from": ref, "to": vname}
        for vname in sorted(views.keys())
        for ref in sorted(upstream[vname])
    ]
    hotspots = []
    for vname, depth in sorted(depths.items()):
        if depth >= max_depth_warn:
            hotspots.append({"kind": "deep_view_chain", "object": vname, "value": depth})
    for obj, kids in sorted(downstream.items()):
        if len(kids) >= 3:
            hotspots.append({"kind": "high_fan_out", "object": obj, "value": len(kids)})
    nodes = [
        {
            "name": vname,
            "kind": "materialized_view" if views[vname]["materialized"] else "view",
            "depth": depths.get(vname, -1),
            "fan_in": len(upstream[vname]),
            "fan_out": len(downstream.get(vname, set())),
        }
        for vname in sorted(views.keys())
    ]
    return {
        "view_count": len(views),
        "materialized_count": sum(1 for v in views.values() if v["materialized"]),
        "base_tables": base_tables,
        "edge_count": len(edges),
        "cycle_count": len(cycles),
        "max_depth": max(depths.values()) if depths else 0,
        "nodes": nodes,
        "edges": edges,
        "hotspots": hotspots,
    }


def compute_refresh_order(sql: str) -> dict[str, Any]:
    views, upstream, downstream = _parse_views(sql)
    cycles = _find_cycles(views, upstream)
    _, waves, order, has_cycle = _compute_depths_and_waves(views, upstream, downstream)
    mat_sql = [f"REFRESH MATERIALIZED VIEW {v};" for v in order if views[v]["materialized"]]
    return {
        "has_cycle": has_cycle,
        "cycles": cycles,
        "refresh_order": order,
        "parallel_waves": waves,
        "refresh_sql": "\n".join(mat_sql),
    }


def detect_view_cycles(sql: str) -> dict[str, Any]:
    views, upstream, _ = _parse_views(sql)
    cycles = _find_cycles(views, upstream)
    return {"cycle_count": len(cycles), "cycles": cycles}


def trace_downstream_impact(sql: str, target: str) -> dict[str, Any]:
    if not isinstance(target, str) or not target.strip():
        raise ValueError("target must be a non-empty string")
    views, _, downstream = _parse_views(sql)
    root = _norm_ident(target)
    visited: set[str] = set()
    queue = deque(sorted(downstream.get(root, set())))
    while queue:
        cur = queue.popleft()
        if cur in visited:
            continue
        visited.add(cur)
        for nxt in sorted(downstream.get(cur, set())):
            if nxt not in visited:
                queue.append(nxt)
    impacted = sorted(visited)
    return {
        "target": root,
        "impacted_count": len(impacted),
        "impacted_views": impacted,
        "impacted_materialized": [v for v in impacted if v in views and views[v]["materialized"]],
    }


def render_lineage_mermaid(sql: str) -> dict[str, Any]:
    views, upstream, _ = _parse_views(sql)
    base_tables = sorted({ref for refs in upstream.values() for ref in refs if ref not in views})
    lines = ["flowchart LR"]
    for tbl in base_tables:
        safe = tbl.replace(".", "_")
        lines.append(f'    {safe}[("{tbl}")]')
    for vname in sorted(views.keys()):
        safe = vname.replace(".", "_")
        if views[vname]["materialized"]:
            lines.append(f'    {safe}[["{vname} (MV)"]]')
        else:
            lines.append(f'    {safe}["{vname}"]')
    for vname in sorted(views.keys()):
        dst = vname.replace(".", "_")
        for ref in sorted(upstream[vname]):
            src = ref.replace(".", "_")
            lines.append(f"    {src} --> {dst}")
    return {"view_count": len(views), "mermaid": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "build_view_lineage":
            result = build_view_lineage(sql=params["sql"], max_depth_warn=int(params.get("max_depth_warn", 3)))
        elif name == "compute_refresh_order":
            result = compute_refresh_order(sql=params["sql"])
        elif name == "detect_view_cycles":
            result = detect_view_cycles(sql=params["sql"])
        elif name == "trace_downstream_impact":
            result = trace_downstream_impact(sql=params["sql"], target=params["target"])
        elif name == "render_lineage_mermaid":
            result = render_lineage_mermaid(sql=params["sql"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQL View Lineage DAG CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as err:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {err}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
