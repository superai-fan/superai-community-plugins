"""Pure-stdlib graph community detection via Label Propagation and modularity."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-graph-community-iq"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_communities",
        "description": "Detect graph communities using deterministic Label Propagation and return modularity Q.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "max_iterations": {"type": "integer"},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "score_modularity",
        "description": "Compute Newman-Girvan modularity Q and intra/inter-community edge stats for a partition.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "partition": {"type": "object"},
            },
            "required": ["edges", "partition"],
        },
    },
    {
        "name": "find_bridge_edges",
        "description": "Identify inter-community bridge edges and boundary nodes for a graph partition.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "partition": {"type": "object"},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "compare_partitions",
        "description": "Compare two node-to-community assignments using Rand index and cluster purity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "partition_a": {"type": "object"},
                "partition_b": {"type": "object"},
            },
            "required": ["partition_a", "partition_b"],
        },
    },
    {
        "name": "cluster_summaries",
        "description": "Summarize size, internal density, hub node, and external edges per detected community.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "partition": {"type": "object"},
            },
            "required": ["edges"],
        },
    },
]


def _build_undirected(edges: list[dict[str, Any]]) -> tuple[dict[str, dict[str, float]], list[tuple[str, str, float]], list[str]]:
    if not isinstance(edges, list) or not edges:
        raise ValueError("edges must be a non-empty list")
    adj: dict[str, dict[str, float]] = defaultdict(dict)
    edge_weights: dict[tuple[str, str], float] = defaultdict(float)
    nodes_set: set[str] = set()
    for idx, raw in enumerate(edges):
        if not isinstance(raw, dict):
            raise ValueError(f"Edge {idx} must be an object")
        u = str(raw.get("src", raw.get("source", ""))).strip()
        v = str(raw.get("dst", raw.get("target", ""))).strip()
        if not u or not v:
            raise ValueError(f"Edge {idx} requires non-empty src and dst")
        w = float(raw.get("weight", 1.0))
        if w <= 0.0:
            raise ValueError(f"Edge {idx} weight must be positive")
        nodes_set.add(u)
        nodes_set.add(v)
        if u == v:
            continue
        key = (u, v) if u < v else (v, u)
        edge_weights[key] += w
        adj[u][v] = edge_weights[key]
        adj[v][u] = edge_weights[key]
    norm_edges = [(u, v, w) for (u, v), w in sorted(edge_weights.items())]
    return {n: dict(adj.get(n, {})) for n in sorted(nodes_set)}, norm_edges, sorted(nodes_set)


def _modularity_q(
    adj: dict[str, dict[str, float]],
    norm_edges: list[tuple[str, str, float]],
    nodes: list[str],
    labels: dict[str, str],
) -> tuple[float, int, int]:
    total_w = sum(w for _, _, w in norm_edges)
    if total_w == 0.0:
        return 0.0, 0, 0
    two_m = 2.0 * total_w
    strength = {n: sum(adj[n].values()) for n in nodes}
    q = 0.0
    for u in nodes:
        lu = labels.get(u, u)
        for v in nodes:
            if labels.get(v, v) != lu:
                continue
            a_uv = adj[u].get(v, 0.0)
            q += a_uv - (strength[u] * strength[v]) / two_m
    q /= two_m
    intra = sum(1 for u, v, _ in norm_edges if labels.get(u, u) == labels.get(v, v))
    inter = len(norm_edges) - intra
    return round(q, 5), intra, inter


def _run_lpa(
    adj: dict[str, dict[str, float]],
    nodes: list[str],
    max_iterations: int = 30,
) -> tuple[dict[str, str], int]:
    if max_iterations < 1 or max_iterations > 200:
        raise ValueError("max_iterations must be between 1 and 200")
    labels = {n: n for n in nodes}
    iters = 0
    for it in range(1, max_iterations + 1):
        iters = it
        changed = False
        # Alternate deterministic traversal order to break symmetric oscillations.
        order = nodes if (it % 2 == 1) else list(reversed(nodes))
        for u in order:
            nbrs = adj.get(u, {})
            if not nbrs:
                continue
            scores: dict[str, float] = defaultdict(float)
            for v, w in nbrs.items():
                scores[labels[v]] += w
            best_label = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[0][0]
            if best_label != labels[u]:
                labels[u] = best_label
                changed = True
        if not changed:
            break

    # Relabel deterministically as c0, c1, ... ordered by smallest member ID.
    groups: dict[str, list[str]] = defaultdict(list)
    for n, lbl in labels.items():
        groups[lbl].append(n)
    ordered_groups = sorted(groups.values(), key=lambda g: (sorted(g)[0], -len(g)))
    canonical: dict[str, str] = {}
    for cid, members in enumerate(ordered_groups):
        cname = f"c{cid}"
        for m in members:
            canonical[m] = cname
    return canonical, iters


def detect_communities(edges: list[dict[str, Any]], max_iterations: int = 30) -> dict[str, Any]:
    """Run deterministic Label Propagation and report partition plus modularity Q."""
    adj, norm_edges, nodes = _build_undirected(edges)
    labels, iters = _run_lpa(adj, nodes, max_iterations=max_iterations)
    q, intra, inter = _modularity_q(adj, norm_edges, nodes, labels)
    groups: dict[str, list[str]] = defaultdict(list)
    for n, c in labels.items():
        groups[c].append(n)
    communities = [
        {"community_id": cid, "size": len(members), "nodes": sorted(members)}
        for cid, members in sorted(groups.items())
    ]
    return {
        "node_count": len(nodes),
        "edge_count": len(norm_edges),
        "iterations": iters,
        "community_count": len(communities),
        "modularity": q,
        "intra_edges": intra,
        "inter_edges": inter,
        "partition": dict(sorted(labels.items())),
        "communities": communities,
    }


def score_modularity(edges: list[dict[str, Any]], partition: dict[str, str]) -> dict[str, Any]:
    """Compute modularity Q for a supplied node-to-community partition."""
    if not isinstance(partition, dict):
        raise ValueError("partition must be an object mapping node -> community")
    adj, norm_edges, nodes = _build_undirected(edges)
    labels = {n: str(partition.get(n, f"solo:{n}")) for n in nodes}
    q, intra, inter = _modularity_q(adj, norm_edges, nodes, labels)
    return {
        "node_count": len(nodes),
        "community_count": len(set(labels.values())),
        "modularity": q,
        "intra_edges": intra,
        "inter_edges": inter,
    }


def find_bridge_edges(edges: list[dict[str, Any]], partition: dict[str, str] | None = None) -> dict[str, Any]:
    """Find inter-community bridge edges and boundary nodes."""
    adj, norm_edges, nodes = _build_undirected(edges)
    labels = (
        {n: str(partition.get(n, f"solo:{n}")) for n in nodes}
        if partition is not None
        else _run_lpa(adj, nodes)[0]
    )
    bridges = []
    boundary_counts: Counter[str] = Counter()
    for u, v, w in norm_edges:
        if labels[u] != labels[v]:
            bridges.append({
                "src": u,
                "dst": v,
                "weight": w,
                "from_community": labels[u],
                "to_community": labels[v],
            })
            boundary_counts[u] += 1
            boundary_counts[v] += 1
    return {
        "bridge_edge_count": len(bridges),
        "bridge_edges": bridges,
        "boundary_nodes": [
            {"node": n, "community": labels[n], "cross_edges": c}
            for n, c in sorted(boundary_counts.items(), key=lambda x: (-x[1], x[0]))
        ],
    }


def compare_partitions(partition_a: dict[str, str], partition_b: dict[str, str]) -> dict[str, Any]:
    """Compare two partitions using Rand index and directional purity."""
    if not isinstance(partition_a, dict) or not isinstance(partition_b, dict):
        raise ValueError("partition_a and partition_b must be objects")
    common = sorted(set(partition_a).intersection(partition_b))
    if len(common) < 2:
        raise ValueError("Partitions must share at least 2 nodes")
    agree = 0
    total_pairs = 0
    for i in range(len(common)):
        a_i = str(partition_a[common[i]])
        b_i = str(partition_b[common[i]])
        for j in range(i + 1, len(common)):
            same_a = a_i == str(partition_a[common[j]])
            same_b = b_i == str(partition_b[common[j]])
            total_pairs += 1
            if same_a == same_b:
                agree += 1
    by_a: dict[str, Counter[str]] = defaultdict(Counter)
    for n in common:
        by_a[str(partition_a[n])][str(partition_b[n])] += 1
    purity = sum(cnt.most_common(1)[0][1] for cnt in by_a.values()) / len(common)
    return {
        "shared_nodes": len(common),
        "rand_index": round(agree / total_pairs, 4),
        "purity_a_to_b": round(purity, 4),
        "communities_a": len({str(partition_a[n]) for n in common}),
        "communities_b": len({str(partition_b[n]) for n in common}),
    }


def cluster_summaries(edges: list[dict[str, Any]], partition: dict[str, str] | None = None) -> dict[str, Any]:
    """Summarize node count, internal density, hub node, and external edges per community."""
    adj, norm_edges, nodes = _build_undirected(edges)
    labels = (
        {n: str(partition.get(n, f"solo:{n}")) for n in nodes}
        if partition is not None
        else _run_lpa(adj, nodes)[0]
    )
    groups: dict[str, list[str]] = defaultdict(list)
    for n, cid in labels.items():
        groups[cid].append(n)
    summaries = []
    for cid, members in sorted(groups.items()):
        mset = set(members)
        intra = sum(1 for u, v, _ in norm_edges if u in mset and v in mset)
        ext = sum(1 for u, v, _ in norm_edges if (u in mset) ^ (v in mset))
        max_e = len(members) * (len(members) - 1) // 2
        hub = max(members, key=lambda n: (len(adj[n]), n))
        summaries.append({
            "community_id": cid,
            "node_count": len(members),
            "intra_edges": intra,
            "external_edges": ext,
            "internal_density": round((intra / max_e) if max_e > 0 else 0.0, 4),
            "hub_node": hub,
            "nodes": sorted(members),
        })
    return {"community_count": len(summaries), "summaries": summaries}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "detect_communities":
            result = detect_communities(args["edges"], max_iterations=int(args.get("max_iterations", 30)))
        elif tool_name == "score_modularity":
            result = score_modularity(args["edges"], args["partition"])
        elif tool_name == "find_bridge_edges":
            result = find_bridge_edges(args["edges"], partition=args.get("partition"))
        elif tool_name == "compare_partitions":
            result = compare_partitions(args["partition_a"], args["partition_b"])
        elif tool_name == "cluster_summaries":
            result = cluster_summaries(args["edges"], partition=args.get("partition"))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Graph community detection toolkit")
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
