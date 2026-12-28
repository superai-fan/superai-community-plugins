"""Pure-stdlib column-level SQL/ETL data-lineage DAG analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-etl-lineage-graph"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_lineage_graph",
        "description": "Build and summarize a column- and table-level data lineage graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "sinks": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "trace_upstream",
        "description": "Trace all upstream source columns feeding a target table.column.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "node": {"type": "string"},
            },
            "required": ["edges", "node"],
        },
    },
    {
        "name": "trace_downstream",
        "description": "Trace all downstream impacted columns and tables from a source column.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "node": {"type": "string"},
            },
            "required": ["edges", "node"],
        },
    },
    {
        "name": "detect_orphans_and_cycles",
        "description": "Detect unused intermediate columns and circular lineage dependencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "declared_consumers": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "emit_blast_radius_report",
        "description": "Emit a JSON and Markdown blast-radius report for modifying one or more columns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "changed_nodes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["edges", "changed_nodes"],
        },
    },
]


def _table_of(col_id: str) -> str:
    return col_id.split(".", 1)[0] if "." in col_id else col_id


def _build_adj(edges: list[dict[str, Any]]) -> tuple[dict[str, list[tuple[str, str]]], dict[str, list[tuple[str, str]]], set[str]]:
    if not isinstance(edges, list) or not edges:
        raise ValueError("edges must be a non-empty list of objects")
    forward: dict[str, list[tuple[str, str]]] = {}
    reverse: dict[str, list[tuple[str, str]]] = {}
    nodes: set[str] = set()

    for idx, e in enumerate(edges):
        if not isinstance(e, dict):
            raise ValueError(f"edge[{idx}] must be an object")
        src = str(e.get("source", "")).strip()
        dst = str(e.get("target", "")).strip()
        if not src or not dst:
            raise ValueError(f"edge[{idx}] requires non-empty 'source' and 'target'")
        tx = str(e.get("transform", "direct"))
        nodes.add(src)
        nodes.add(dst)
        forward.setdefault(src, []).append((dst, tx))
        reverse.setdefault(dst, []).append((src, tx))

    for n in nodes:
        forward.setdefault(n, [])
        reverse.setdefault(n, [])
    return (forward, reverse, nodes)


def _find_cycles(forward: dict[str, list[tuple[str, str]]], nodes: set[str]) -> list[str]:
    visiting: set[str] = set()
    visited: set[str] = set()
    cycled: set[str] = set()

    def dfs(u: str) -> None:
        if u in visited:
            return
        if u in visiting:
            cycled.add(u)
            return
        visiting.add(u)
        for v, _ in forward.get(u, []):
            dfs(v)
        visiting.remove(u)
        visited.add(u)

    for n in sorted(nodes):
        dfs(n)
    return sorted(cycled)


def build_lineage_graph(edges: list[dict[str, Any]], sinks: list[str] | None = None) -> dict[str, Any]:
    """Build and summarize column- and table-level lineage graphs."""
    forward, reverse, nodes = _build_adj(edges)
    roots = sorted(n for n in nodes if not reverse[n])
    leaf_sinks = sorted(n for n in nodes if not forward[n])
    tables = sorted({_table_of(n) for n in nodes})
    table_edges = sorted({(_table_of(u), _table_of(v)) for u, nbrs in forward.items() for v, _ in nbrs if _table_of(u) != _table_of(v)})
    cycles = _find_cycles(forward, nodes)

    declared_set = set(sinks or [])
    unmatched_sinks = sorted(declared_set - nodes) if declared_set else []
    return {
        "column_count": len(nodes),
        "edge_count": len(edges),
        "table_count": len(tables),
        "table_edge_count": len(table_edges),
        "source_roots": roots,
        "terminal_sinks": leaf_sinks,
        "tables": tables,
        "table_edges": [{"source_table": a, "target_table": b} for a, b in table_edges],
        "has_cycles": len(cycles) > 0,
        "cycle_nodes": cycles,
        "unmatched_declared_sinks": unmatched_sinks,
    }


def _bfs_trace(adj: dict[str, list[tuple[str, str]]], start: str) -> tuple[list[dict[str, Any]], list[str]]:
    visited: dict[str, int] = {start: 0}
    paths: list[dict[str, Any]] = []
    q: deque[str] = deque([start])
    while q:
        u = q.popleft()
        depth = visited[u]
        for v, tx in adj.get(u, []):
            if v not in visited:
                visited[v] = depth + 1
                paths.append({"from": u, "to": v, "transform": tx, "depth": depth + 1})
                q.append(v)
    related = sorted(k for k in visited if k != start)
    return (paths, related)


def trace_upstream(edges: list[dict[str, Any]], node: str) -> dict[str, Any]:
    """Trace all upstream origin columns contributing to node."""
    _, reverse, nodes = _build_adj(edges)
    if node not in nodes:
        raise ValueError(f"node '{node}' not found in lineage graph")
    links, upstream_cols = _bfs_trace(reverse, node)
    origins = sorted(c for c in upstream_cols if not reverse[c])
    return {
        "node": node,
        "upstream_count": len(upstream_cols),
        "origin_columns": origins,
        "upstream_columns": upstream_cols,
        "upstream_tables": sorted({_table_of(c) for c in upstream_cols}),
        "links": links,
    }


def trace_downstream(edges: list[dict[str, Any]], node: str) -> dict[str, Any]:
    """Trace all downstream impacted columns and tables from node."""
    forward, _, nodes = _build_adj(edges)
    if node not in nodes:
        raise ValueError(f"node '{node}' not found in lineage graph")
    links, downstream_cols = _bfs_trace(forward, node)
    sinks = sorted(c for c in downstream_cols if not forward[c])
    return {
        "node": node,
        "impacted_count": len(downstream_cols),
        "terminal_sinks": sinks,
        "impacted_columns": downstream_cols,
        "impacted_tables": sorted({_table_of(c) for c in downstream_cols}),
        "links": links,
    }


def detect_orphans_and_cycles(
    edges: list[dict[str, Any]],
    declared_consumers: list[str] | None = None,
) -> dict[str, Any]:
    """Detect circular derivation loops and orphan nodes not feeding consumers."""
    forward, reverse, nodes = _build_adj(edges)
    cycles = _find_cycles(forward, nodes)
    consumers = set(declared_consumers) if declared_consumers else {n for n in nodes if not forward[n]}
    reaches_consumer: set[str] = set()
    q: deque[str] = deque(c for c in consumers if c in nodes)
    while q:
        u = q.popleft()
        if u in reaches_consumer:
            continue
        reaches_consumer.add(u)
        for p, _ in reverse.get(u, []):
            if p not in reaches_consumer:
                q.append(p)
    orphans = sorted(nodes - reaches_consumer)
    return {
        "has_cycles": len(cycles) > 0,
        "cycle_nodes": cycles,
        "consumer_count": len(consumers),
        "orphan_count": len(orphans),
        "orphan_columns": orphans,
    }


def emit_blast_radius_report(edges: list[dict[str, Any]], changed_nodes: list[str]) -> dict[str, Any]:
    """Emit a combined change blast-radius report for modifying one or more columns."""
    if not isinstance(changed_nodes, list) or not changed_nodes:
        raise ValueError("changed_nodes must be a non-empty list")
    all_impacted_cols: set[str] = set()
    all_impacted_tables: set[str] = set()
    all_sinks: set[str] = set()
    per_node: list[dict[str, Any]] = []

    for cn in changed_nodes:
        tr = trace_downstream(edges, str(cn))
        all_impacted_cols.update(tr["impacted_columns"])
        all_impacted_tables.update(tr["impacted_tables"])
        all_sinks.update(tr["terminal_sinks"])
        per_node.append({
            "node": cn,
            "impacted_count": tr["impacted_count"],
            "impacted_tables": tr["impacted_tables"],
        })

    severity = "high" if len(all_impacted_tables) >= 4 else ("medium" if len(all_impacted_tables) >= 2 else "low")
    lines = [
        "# Lineage Blast-Radius Report",
        "",
        f"- Changed columns: {', '.join(changed_nodes)}",
        f"- Impacted columns: {len(all_impacted_cols)} | Impacted tables: {len(all_impacted_tables)} | Severity: {severity.upper()}",
        f"- Terminal sinks affected: {', '.join(sorted(all_sinks)) or 'none'}",
    ]
    return {
        "severity": severity,
        "changed_nodes": list(changed_nodes),
        "impacted_columns": sorted(all_impacted_cols),
        "impacted_tables": sorted(all_impacted_tables),
        "terminal_sinks": sorted(all_sinks),
        "per_node": per_node,
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_lineage_graph":
            result = build_lineage_graph(args["edges"], args.get("sinks"))
        elif tool_name == "trace_upstream":
            result = trace_upstream(args["edges"], str(args["node"]))
        elif tool_name == "trace_downstream":
            result = trace_downstream(args["edges"], str(args["node"]))
        elif tool_name == "detect_orphans_and_cycles":
            result = detect_orphans_and_cycles(args["edges"], args.get("declared_consumers"))
        elif tool_name == "emit_blast_radius_report":
            result = emit_blast_radius_report(args["edges"], args["changed_nodes"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Column-level ETL lineage graph analyzer")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
