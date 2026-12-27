"""Ecosystem dependency-hub and centrality analyzer.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from collections import Counter, deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-graph-hub"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_hub_centrality",
        "description": "Compute in-degree, out-degree, and PageRank centrality across a plugin dependency graph.",
        "inputSchema": {
            "type": "object",
            "required": ["edges"],
            "properties": {
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "damping": {"type": "number"},
                "top_k": {"type": "integer"},
            },
        },
    },
    {
        "name": "detect_isolated_singletons",
        "description": "Detect isolated singleton plugins and weakly connected graph components.",
        "inputSchema": {
            "type": "object",
            "required": ["edges"],
            "properties": {
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
            },
        },
    },
    {
        "name": "find_bridge_categories",
        "description": "Identify cross-category bridge edges and hub plugins connecting multiple categories.",
        "inputSchema": {
            "type": "object",
            "required": ["nodes", "edges"],
            "properties": {
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
            },
        },
    },
    {
        "name": "recommend_starter_kits",
        "description": "Build starter kits anchored on top ecosystem hubs and their immediate neighbors.",
        "inputSchema": {
            "type": "object",
            "required": ["edges"],
            "properties": {
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "kit_count": {"type": "integer"},
                "max_kit_size": {"type": "integer"},
            },
        },
    },
    {
        "name": "render_ecosystem_hub_report",
        "description": "Render a Markdown ecosystem hub, singleton, and bridge-category report.",
        "inputSchema": {
            "type": "object",
            "required": ["edges"],
            "properties": {
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "title": {"type": "string"},
            },
        },
    },
]


def _load_graph(
    args: dict[str, Any],
) -> tuple[dict[str, str], list[tuple[str, str]], dict[str, list[str]], dict[str, list[str]]]:
    node_cats: dict[str, str] = {}
    for item in args.get("nodes") or []:
        if isinstance(item, str) and item.strip():
            node_cats[item.strip()] = "general"
        elif isinstance(item, dict):
            nid = str(item.get("id") or item.get("slug") or "").strip()
            if nid:
                node_cats[nid] = str(item.get("category") or "general").strip()

    raw_edges = args.get("edges")
    if not isinstance(raw_edges, list):
        raise ValueError("'edges' must be a list.")
    edges: list[tuple[str, str]] = []
    out_adj: dict[str, list[str]] = {}
    in_adj: dict[str, list[str]] = {}
    seen_edges: set[tuple[str, str]] = set()
    for idx, entry in enumerate(raw_edges):
        if not isinstance(entry, dict):
            raise ValueError(f"Edge #{idx} must be an object.")
        src = str(entry.get("source") or entry.get("from") or "").strip()
        dst = str(entry.get("target") or entry.get("to") or "").strip()
        if not src or not dst:
            raise ValueError(f"Edge #{idx} requires non-empty 'source' and 'target'.")
        node_cats.setdefault(src, "general")
        node_cats.setdefault(dst, "general")
        pair = (src, dst)
        if pair not in seen_edges:
            seen_edges.add(pair)
            edges.append(pair)
            out_adj.setdefault(src, []).append(dst)
            in_adj.setdefault(dst, []).append(src)
    return node_cats, edges, out_adj, in_adj


def _compute_pagerank(
    nodes: list[str],
    out_adj: dict[str, list[str]],
    damping: float = 0.85,
    iterations: int = 40,
) -> dict[str, float]:
    n = len(nodes)
    if n == 0:
        return {}
    ranks = {node: 1.0 / n for node in nodes}
    base = (1.0 - damping) / n
    for _ in range(iterations):
        dangling_sum = sum(ranks[node] for node in nodes if not out_adj.get(node))
        next_ranks = {node: base + damping * (dangling_sum / n) for node in nodes}
        for src in nodes:
            targets = out_adj.get(src)
            if not targets:
                continue
            share = damping * (ranks[src] / len(targets))
            for dst in targets:
                next_ranks[dst] += share
        diff = sum(abs(next_ranks[k] - ranks[k]) for k in nodes)
        ranks = next_ranks
        if diff < 1e-7:
            break
    return {k: round(v, 5) for k, v in sorted(ranks.items())}


def _tool_analyze_hub_centrality(args: dict[str, Any]) -> dict[str, Any]:
    damping = float(args.get("damping", 0.85))
    if not (0.0 < damping < 1.0):
        raise ValueError("damping must be strictly between 0 and 1.")
    top_k = max(1, int(args.get("top_k", 10)))
    node_cats, edges, out_adj, in_adj = _load_graph(args)
    nodes = sorted(node_cats.keys())
    ranks = _compute_pagerank(nodes, out_adj, damping=damping)

    metrics: list[dict[str, Any]] = []
    for node in nodes:
        in_deg = len(in_adj.get(node, []))
        out_deg = len(out_adj.get(node, []))
        metrics.append(
            {
                "node": node,
                "category": node_cats[node],
                "in_degree": in_deg,
                "out_degree": out_deg,
                "total_degree": in_deg + out_deg,
                "pagerank": ranks[node],
            }
        )
    metrics.sort(key=lambda m: (-m["pagerank"], -m["in_degree"], m["node"]))
    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "top_hubs": metrics[:top_k],
        "metrics": metrics,
    }


def _tool_detect_isolated_singletons(args: dict[str, Any]) -> dict[str, Any]:
    node_cats, _, out_adj, in_adj = _load_graph(args)
    undirected: dict[str, set[str]] = {n: set() for n in node_cats}
    for src, targets in out_adj.items():
        for dst in targets:
            undirected[src].add(dst)
            undirected[dst].add(src)

    singletons = sorted(n for n, nbrs in undirected.items() if not nbrs)
    visited: set[str] = set()
    components: list[list[str]] = []
    for node in sorted(node_cats.keys()):
        if node in visited:
            continue
        comp: list[str] = []
        queue: deque[str] = deque([node])
        visited.add(node)
        while queue:
            curr = queue.popleft()
            comp.append(curr)
            for nxt in sorted(undirected[curr]):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        components.append(sorted(comp))
    components.sort(key=lambda c: (-len(c), c[0]))
    return {
        "isolated_singletons": singletons,
        "components": components,
        "summary": {
            "node_count": len(node_cats),
            "singleton_count": len(singletons),
            "component_count": len(components),
            "largest_component_size": len(components[0]) if components else 0,
        },
    }


def _tool_find_bridge_categories(args: dict[str, Any]) -> dict[str, Any]:
    node_cats, edges, out_adj, in_adj = _load_graph(args)
    bridge_edges: list[dict[str, str]] = []
    cat_pairs: Counter[tuple[str, str]] = Counter()
    node_neighbor_cats: dict[str, set[str]] = {}

    for src, dst in edges:
        c_src, c_dst = node_cats[src], node_cats[dst]
        if c_src != c_dst:
            bridge_edges.append({"source": src, "target": dst, "from_category": c_src, "to_category": c_dst})
            pair = tuple(sorted((c_src, c_dst)))
            cat_pairs[pair] += 1
            node_neighbor_cats.setdefault(src, {c_src}).add(c_dst)
            node_neighbor_cats.setdefault(dst, {c_dst}).add(c_src)

    bridge_nodes = [
        {"node": node, "home_category": node_cats[node], "connected_categories": sorted(cats), "span": len(cats)}
        for node, cats in node_neighbor_cats.items()
    ]
    bridge_nodes.sort(key=lambda b: (-b["span"], b["node"]))
    return {
        "bridge_edges": bridge_edges,
        "bridge_nodes": bridge_nodes,
        "category_pairs": [{"pair": list(pair), "edge_count": cnt} for pair, cnt in cat_pairs.most_common()],
        "summary": {
            "bridge_edge_count": len(bridge_edges),
            "bridge_node_count": len(bridge_nodes),
            "category_pair_count": len(cat_pairs),
        },
    }


def _tool_recommend_starter_kits(args: dict[str, Any]) -> dict[str, Any]:
    kit_count = max(1, int(args.get("kit_count", 3)))
    max_size = max(2, int(args.get("max_kit_size", 5)))
    centrality = _tool_analyze_hub_centrality(args)
    node_cats, _, out_adj, in_adj = _load_graph(args)

    kits: list[dict[str, Any]] = []
    for hub_rec in centrality["top_hubs"][:kit_count]:
        hub = hub_rec["node"]
        dependents = sorted(in_adj.get(hub, []))
        deps = sorted(out_adj.get(hub, []))
        members = [hub]
        for peer in dependents + deps:
            if peer not in members and len(members) < max_size:
                members.append(peer)
        cats = sorted({node_cats[m] for m in members})
        kits.append(
            {
                "kit_id": f"kit-{hub}",
                "anchor_hub": hub,
                "anchor_pagerank": hub_rec["pagerank"],
                "members": members,
                "categories": cats,
            }
        )
    return {"kits": kits, "summary": {"kit_count": len(kits), "anchor_hubs": [k["anchor_hub"] for k in kits]}}


def _tool_render_ecosystem_hub_report(args: dict[str, Any]) -> dict[str, Any]:
    hubs = _tool_analyze_hub_centrality({**args, "top_k": 5})
    iso = _tool_detect_isolated_singletons(args)
    bridges = _tool_find_bridge_categories({**args, "nodes": args.get("nodes") or []})
    title = str(args.get("title") or "Ecosystem Dependency Hub Report").strip()
    lines = [
        f"# {title}",
        "",
        f"- Nodes: **{hubs['node_count']}** | Edges: **{hubs['edge_count']}** | Components: **{iso['summary']['component_count']}**",
        f"- Isolated singletons: **{iso['summary']['singleton_count']}** | Bridge edges: **{bridges['summary']['bridge_edge_count']}**",
        "",
        "## Top Ecosystem Hubs",
        "",
    ]
    for item in hubs["top_hubs"]:
        lines.append(
            f"- `{item['node']}` ({item['category']}): PR `{item['pagerank']}`, in-deg `{item['in_degree']}`, out-deg `{item['out_degree']}`"
        )
    if iso["isolated_singletons"]:
        lines.extend(["", "## Isolated Singletons", ""])
        for s in iso["isolated_singletons"][:10]:
            lines.append(f"- `{s}`")
    return {
        "markdown": "\n".join(lines) + "\n",
        "top_hub": hubs["top_hubs"][0]["node"] if hubs["top_hubs"] else None,
        "singleton_count": iso["summary"]["singleton_count"],
    }


_DISPATCH = {
    "analyze_hub_centrality": _tool_analyze_hub_centrality,
    "detect_isolated_singletons": _tool_detect_isolated_singletons,
    "find_bridge_categories": _tool_find_bridge_categories,
    "recommend_starter_kits": _tool_recommend_starter_kits,
    "render_ecosystem_hub_report": _tool_render_ecosystem_hub_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="catalog-graph-hub")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
