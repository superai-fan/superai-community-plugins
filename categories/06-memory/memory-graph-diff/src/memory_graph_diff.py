"""Pure-stdlib knowledge-graph snapshot differ and migration patch builder."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-memory-graph-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_graphs",
        "description": "Compare v1 vs v2 knowledge-graph snapshots for added, removed, renamed nodes, edges, and new orphans.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "detect_merges_splits",
        "description": "Detect connected-component or explicit-cluster merges and splits between snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "generate_patch",
        "description": "Generate an ordered list of migration patch ops transforming before into after.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "apply_patch",
        "description": "Apply a migration patch to a graph snapshot and return the updated graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "graph": {"type": "object"},
                "operations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["graph", "operations"],
        },
    },
    {
        "name": "summarize_churn",
        "description": "Compute churn ratios, orphan delta, and breaking-change risk across snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
]


def _normalize_graph(graph: dict[str, Any], label: str) -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str, str], dict[str, Any]]]:
    if not isinstance(graph, dict):
        raise ValueError(f"{label} must be a graph object with 'nodes' and 'edges'")
    raw_nodes = graph.get("nodes", [])
    raw_edges = graph.get("edges", [])
    if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
        raise ValueError(f"{label}.nodes and {label}.edges must be lists")

    nodes: dict[str, dict[str, Any]] = {}
    for item in raw_nodes:
        if isinstance(item, str):
            nid = item.strip()
            nodes[nid] = {"id": nid, "label": nid, "type": "entity", "cluster": None}
        elif isinstance(item, dict):
            nid = str(item.get("id", "")).strip()
            if not nid:
                raise ValueError(f"{label} node requires non-empty id")
            nodes[nid] = {
                "id": nid,
                "label": str(item.get("label", nid) or nid).strip(),
                "type": str(item.get("type", "entity") or "entity").strip(),
                "cluster": str(item["cluster"]).strip() if item.get("cluster") else None,
            }
        else:
            raise ValueError(f"Unsupported node entry in {label}")

    edges: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in raw_edges:
        if not isinstance(item, dict):
            raise ValueError(f"{label} edge must be an object")
        src = str(item.get("src", item.get("source", ""))).strip()
        dst = str(item.get("dst", item.get("target", ""))).strip()
        rel = str(item.get("rel", item.get("relation", "related")) or "related").strip()
        if not src or not dst:
            raise ValueError(f"{label} edge requires non-empty src and dst")
        weight = float(item.get("weight", 1.0))
        edges[(src, rel, dst)] = {"src": src, "rel": rel, "dst": dst, "weight": weight}
        nodes.setdefault(src, {"id": src, "label": src, "type": "entity", "cluster": None})
        nodes.setdefault(dst, {"id": dst, "label": dst, "type": "entity", "cluster": None})

    return nodes, edges


def _orphans(nodes: dict[str, dict[str, Any]], edges: dict[tuple[str, str, str], dict[str, Any]]) -> set[str]:
    connected = {s for s, _, _ in edges}.union(d for _, _, d in edges)
    return set(nodes.keys()) - connected


def _components(nodes: dict[str, dict[str, Any]], edges: dict[tuple[str, str, str], dict[str, Any]]) -> dict[str, str]:
    """Return map node_id -> deterministic component label."""
    adj: dict[str, set[str]] = {nid: set() for nid in nodes}
    for s, _, d in edges:
        adj[s].add(d)
        adj[d].add(s)
    comp_map: dict[str, str] = {}
    for nid in sorted(nodes.keys()):
        if nid in comp_map:
            continue
        stack = [nid]
        members: list[str] = []
        visited = {nid}
        while stack:
            cur = stack.pop()
            members.append(cur)
            for nbr in adj[cur]:
                if nbr not in visited:
                    visited.add(nbr)
                    stack.append(nbr)
        cid = f"comp-{min(members)}"
        for m in members:
            comp_map[m] = cid
    return comp_map


def diff_graphs(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compare two graph snapshots across nodes, edges, labels, and orphans."""
    n1, e1 = _normalize_graph(before, "before")
    n2, e2 = _normalize_graph(after, "after")

    added_nodes = [n2[nid] for nid in sorted(set(n2) - set(n1))]
    removed_nodes = [n1[nid] for nid in sorted(set(n1) - set(n2))]
    renamed_nodes = []
    modified_nodes = []
    for nid in sorted(set(n1).intersection(n2)):
        a, b = n1[nid], n2[nid]
        if a["label"] != b["label"]:
            renamed_nodes.append({"id": nid, "old_label": a["label"], "new_label": b["label"]})
        if a["type"] != b["type"] or a["cluster"] != b["cluster"]:
            modified_nodes.append({
                "id": nid,
                "old_type": a["type"],
                "new_type": b["type"],
                "old_cluster": a["cluster"],
                "new_cluster": b["cluster"],
            })

    added_edges = [e2[k] for k in sorted(set(e2) - set(e1))]
    removed_edges = [e1[k] for k in sorted(set(e1) - set(e2))]
    reweighted_edges = []
    for k in sorted(set(e1).intersection(e2)):
        if e1[k]["weight"] != e2[k]["weight"]:
            reweighted_edges.append({
                "src": k[0],
                "rel": k[1],
                "dst": k[2],
                "old_weight": e1[k]["weight"],
                "new_weight": e2[k]["weight"],
            })

    o1 = _orphans(n1, e1)
    o2 = _orphans(n2, e2)
    new_orphans = sorted(o2 - o1)
    resolved_orphans = sorted(o1 - o2)

    return {
        "before_counts": {"nodes": len(n1), "edges": len(e1), "orphans": len(o1)},
        "after_counts": {"nodes": len(n2), "edges": len(e2), "orphans": len(o2)},
        "added_nodes": added_nodes,
        "removed_nodes": removed_nodes,
        "renamed_nodes": renamed_nodes,
        "modified_nodes": modified_nodes,
        "added_edges": added_edges,
        "removed_edges": removed_edges,
        "reweighted_edges": reweighted_edges,
        "new_orphans": new_orphans,
        "resolved_orphans": resolved_orphans,
    }


def detect_merges_splits(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Detect connected-component merges and splits over shared nodes."""
    n1, e1 = _normalize_graph(before, "before")
    n2, e2 = _normalize_graph(after, "after")
    shared = sorted(set(n1).intersection(n2))
    c1 = _components(n1, e1)
    c2 = _components(n2, e2)

    after_from_before: dict[str, set[str]] = defaultdict(set)
    before_into_after: dict[str, set[str]] = defaultdict(set)
    for nid in shared:
        after_from_before[c1[nid]].add(c2[nid])
        before_into_after[c2[nid]].add(c1[nid])

    splits = [
        {"before_component": bc, "after_components": sorted(acs)}
        for bc, acs in sorted(after_from_before.items())
        if len(acs) > 1
    ]
    merges = [
        {"after_component": ac, "before_components": sorted(bcs)}
        for ac, bcs in sorted(before_into_after.items())
        if len(bcs) > 1
    ]
    return {
        "shared_nodes": len(shared),
        "before_components": len(set(c1.values())),
        "after_components": len(set(c2.values())),
        "merge_count": len(merges),
        "split_count": len(splits),
        "merges": merges,
        "splits": splits,
    }


def generate_patch(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Emit ordered migration patch operations converting before into after."""
    diff = diff_graphs(before, after)
    ops: list[dict[str, Any]] = []
    for node in diff["added_nodes"]:
        ops.append({"op": "add_node", "node": node})
    for ren in diff["renamed_nodes"]:
        ops.append({"op": "update_node", "id": ren["id"], "label": ren["new_label"]})
    for mod_n in diff["modified_nodes"]:
        ops.append({"op": "update_node", "id": mod_n["id"], "type": mod_n["new_type"], "cluster": mod_n["new_cluster"]})
    for edge in diff["added_edges"]:
        ops.append({"op": "add_edge", "edge": edge})
    for rw in diff["reweighted_edges"]:
        ops.append({"op": "update_edge", "src": rw["src"], "rel": rw["rel"], "dst": rw["dst"], "weight": rw["new_weight"]})
    for edge in diff["removed_edges"]:
        ops.append({"op": "remove_edge", "src": edge["src"], "rel": edge["rel"], "dst": edge["dst"]})
    for node in diff["removed_nodes"]:
        ops.append({"op": "remove_node", "id": node["id"]})
    return {"op_count": len(ops), "operations": ops}


def apply_patch(graph: dict[str, Any], operations: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply migration patch operations to a graph snapshot."""
    if not isinstance(operations, list):
        raise ValueError("operations must be a list")
    nodes, edges = _normalize_graph(graph, "graph")
    applied = 0
    for idx, op in enumerate(operations):
        if not isinstance(op, dict):
            raise ValueError(f"Operation {idx} must be an object")
        kind = str(op.get("op", "")).lower()
        if kind == "add_node":
            n = op["node"]
            nid = str(n["id"]).strip()
            nodes[nid] = {
                "id": nid,
                "label": str(n.get("label", nid)),
                "type": str(n.get("type", "entity")),
                "cluster": n.get("cluster"),
            }
        elif kind == "update_node":
            nid = str(op["id"]).strip()
            if nid not in nodes:
                raise ValueError(f"update_node id not found: {nid}")
            for field in ("label", "type", "cluster"):
                if field in op:
                    nodes[nid][field] = op[field]
        elif kind == "remove_node":
            nid = str(op["id"]).strip()
            nodes.pop(nid, None)
            edges = {k: v for k, v in edges.items() if k[0] != nid and k[2] != nid}
        elif kind == "add_edge":
            e = op["edge"]
            key = (str(e["src"]).strip(), str(e.get("rel", "related")).strip(), str(e["dst"]).strip())
            edges[key] = {"src": key[0], "rel": key[1], "dst": key[2], "weight": float(e.get("weight", 1.0))}
        elif kind == "update_edge":
            key = (str(op["src"]).strip(), str(op.get("rel", "related")).strip(), str(op["dst"]).strip())
            if key not in edges:
                raise ValueError(f"update_edge not found: {key}")
            edges[key]["weight"] = float(op["weight"])
        elif kind == "remove_edge":
            key = (str(op["src"]).strip(), str(op.get("rel", "related")).strip(), str(op["dst"]).strip())
            edges.pop(key, None)
        else:
            raise ValueError(f"Unsupported patch op: {kind!r}")
        applied += 1

    return {
        "operations_applied": applied,
        "graph": {
            "nodes": [nodes[nid] for nid in sorted(nodes.keys())],
            "edges": [edges[k] for k in sorted(edges.keys())],
        },
    }


def summarize_churn(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compute node/edge churn ratios and change risk level."""
    diff = diff_graphs(before, after)
    ms = detect_merges_splits(before, after)
    base_n = max(1, diff["before_counts"]["nodes"])
    base_e = max(1, diff["before_counts"]["edges"])
    node_changes = len(diff["added_nodes"]) + len(diff["removed_nodes"]) + len(diff["renamed_nodes"])
    edge_changes = len(diff["added_edges"]) + len(diff["removed_edges"]) + len(diff["reweighted_edges"])
    node_churn = node_changes / base_n
    edge_churn = edge_changes / base_e
    breaking = len(diff["removed_nodes"]) + len(diff["removed_edges"]) + len(diff["new_orphans"])
    risk = "high" if (breaking >= 3 or node_churn > 0.5) else ("medium" if breaking >= 1 else "low")
    return {
        "node_churn_ratio": round(node_churn, 4),
        "edge_churn_ratio": round(edge_churn, 4),
        "new_orphan_count": len(diff["new_orphans"]),
        "merge_count": ms["merge_count"],
        "split_count": ms["split_count"],
        "breaking_changes": breaking,
        "risk_level": risk,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "diff_graphs":
            result = diff_graphs(args["before"], args["after"])
        elif tool_name == "detect_merges_splits":
            result = detect_merges_splits(args["before"], args["after"])
        elif tool_name == "generate_patch":
            result = generate_patch(args["before"], args["after"])
        elif tool_name == "apply_patch":
            result = apply_patch(args["graph"], args["operations"])
        elif tool_name == "summarize_churn":
            result = summarize_churn(args["before"], args["after"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Knowledge-graph snapshot differ")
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
