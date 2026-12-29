"""Publisher-verifier-dependency web-of-trust graph analyzer.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from collections import deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-trust-graph"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "propagate_trust_scores",
        "description": "Propagate transitive trust scores from root verifiers with cycle-safe decay.",
        "inputSchema": {
            "type": "object",
            "required": ["roots", "edges"],
            "properties": {
                "roots": {"type": "array"},
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "decay": {"type": "number"},
                "min_threshold": {"type": "number"},
            },
        },
    },
    {
        "name": "detect_unverified_paths",
        "description": "Detect nodes or plugins lacking any valid path from trusted root verifiers.",
        "inputSchema": {
            "type": "object",
            "required": ["roots", "edges"],
            "properties": {
                "roots": {"type": "array"},
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "min_edge_weight": {"type": "number"},
                "plugin_nodes": {"type": "array"},
            },
        },
    },
    {
        "name": "compute_blast_radius",
        "description": "Compute transitive downstream impact if one or more graph nodes are compromised.",
        "inputSchema": {
            "type": "object",
            "required": ["compromised", "edges"],
            "properties": {
                "compromised": {},
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
            },
        },
    },
    {
        "name": "rank_trust_bottlenecks",
        "description": "Rank non-root nodes whose removal drops verified trust coverage the most.",
        "inputSchema": {
            "type": "object",
            "required": ["roots", "edges"],
            "properties": {
                "roots": {"type": "array"},
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "top_k": {"type": "integer"},
            },
        },
    },
    {
        "name": "render_trust_report",
        "description": "Render a Markdown web-of-trust report combining scores, gaps, and bottlenecks.",
        "inputSchema": {
            "type": "object",
            "required": ["roots", "edges"],
            "properties": {
                "roots": {"type": "array"},
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "decay": {"type": "number"},
                "min_threshold": {"type": "number"},
                "title": {"type": "string"},
            },
        },
    },
]


def _normalize_graph(
    args: dict[str, Any],
    min_edge_weight: float = 0.0,
) -> tuple[set[str], list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    nodes: set[str] = set()
    for raw_node in args.get("nodes") or []:
        if isinstance(raw_node, str) and raw_node.strip():
            nodes.add(raw_node.strip())
        elif isinstance(raw_node, dict):
            nid = str(raw_node.get("id") or "").strip()
            if nid:
                nodes.add(nid)

    edges: list[dict[str, Any]] = []
    adjacency: dict[str, list[dict[str, Any]]] = {}
    for idx, raw_edge in enumerate(args.get("edges") or []):
        if not isinstance(raw_edge, dict):
            raise ValueError(f"Edge #{idx} must be an object.")
        src = str(raw_edge.get("source") or raw_edge.get("from") or "").strip()
        dst = str(raw_edge.get("target") or raw_edge.get("to") or "").strip()
        if not src or not dst:
            raise ValueError(f"Edge #{idx} requires non-empty 'source' and 'target'.")
        weight = float(raw_edge.get("weight", 1.0))
        if not (0.0 <= weight <= 1.0):
            raise ValueError(f"Edge weight for {src}->{dst} must be within [0, 1].")
        kind = str(raw_edge.get("kind") or "attestation").strip().lower()
        nodes.add(src)
        nodes.add(dst)
        if weight < min_edge_weight:
            continue
        edge = {"source": src, "target": dst, "weight": weight, "kind": kind}
        edges.append(edge)
        adjacency.setdefault(src, []).append(edge)

    return nodes, edges, adjacency


def _normalize_roots(raw_roots: Any, nodes: set[str]) -> list[str]:
    if not isinstance(raw_roots, list):
        raise ValueError("'roots' must be a list of node identifiers.")
    roots: list[str] = []
    for item in raw_roots:
        nid = str(item).strip()
        if nid:
            roots.append(nid)
            nodes.add(nid)
    return sorted(set(roots))


def _propagate(
    roots: list[str],
    nodes: set[str],
    adjacency: dict[str, list[dict[str, Any]]],
    decay: float,
) -> tuple[dict[str, float], dict[str, int]]:
    scores: dict[str, float] = {n: 0.0 for n in nodes}
    depths: dict[str, int] = {}
    queue: deque[str] = deque()
    for root in roots:
        scores[root] = 1.0
        depths[root] = 0
        queue.append(root)

    # Relax edges until scores converge; decay < 1 guarantees termination on cycles
    max_steps = max(20, len(nodes) * 6)
    steps = 0
    while queue and steps < max_steps:
        steps += 1
        curr = queue.popleft()
        curr_score = scores[curr]
        curr_depth = depths[curr]
        for edge in adjacency.get(curr, []):
            nxt = edge["target"]
            candidate = curr_score * edge["weight"] * decay
            if candidate > scores[nxt] + 1e-6:
                scores[nxt] = candidate
                depths[nxt] = curr_depth + 1
                queue.append(nxt)

    rounded = {k: round(v, 4) for k, v in sorted(scores.items())}
    return rounded, depths


def _reachable_from(
    starts: list[str],
    adjacency: dict[str, list[dict[str, Any]]],
    excluded: set[str] | None = None,
) -> set[str]:
    blocked = excluded or set()
    visited: set[str] = set()
    queue: deque[str] = deque()
    for start in starts:
        if start not in blocked and start not in visited:
            visited.add(start)
            queue.append(start)
    while queue:
        curr = queue.popleft()
        for edge in adjacency.get(curr, []):
            nxt = edge["target"]
            if nxt not in blocked and nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return visited


def _tool_propagate_trust_scores(args: dict[str, Any]) -> dict[str, Any]:
    decay = float(args.get("decay", 0.9))
    if not (0.0 < decay <= 1.0):
        raise ValueError("decay must be in (0, 1].")
    min_threshold = float(args.get("min_threshold", 0.5))
    nodes, edges, adjacency = _normalize_graph(args)
    roots = _normalize_roots(args.get("roots"), nodes)
    scores, depths = _propagate(roots, nodes, adjacency, decay)

    trusted = [n for n, s in scores.items() if s >= min_threshold]
    untrusted = [n for n, s in scores.items() if s < min_threshold]
    return {
        "roots": roots,
        "decay": decay,
        "min_threshold": min_threshold,
        "scores": scores,
        "depths": {k: depths[k] for k in sorted(depths)},
        "trusted_nodes": trusted,
        "untrusted_nodes": untrusted,
        "summary": {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "trusted_count": len(trusted),
            "untrusted_count": len(untrusted),
            "coverage_pct": round(100.0 * len(trusted) / max(1, len(nodes)), 1),
        },
    }


def _tool_detect_unverified_paths(args: dict[str, Any]) -> dict[str, Any]:
    min_weight = float(args.get("min_edge_weight", 0.01))
    nodes, _, adjacency = _normalize_graph(args, min_edge_weight=min_weight)
    roots = _normalize_roots(args.get("roots"), nodes)
    reached = _reachable_from(roots, adjacency)
    plugin_filter = {str(p).strip() for p in args.get("plugin_nodes") or [] if str(p).strip()}
    target_set = plugin_filter if plugin_filter else nodes

    unverified = sorted(n for n in target_set if n not in reached)
    verified = sorted(n for n in target_set if n in reached)
    return {
        "roots": roots,
        "verified_nodes": verified,
        "unverified_nodes": unverified,
        "summary": {
            "checked_count": len(target_set),
            "verified_count": len(verified),
            "unverified_count": len(unverified),
            "all_verified": len(unverified) == 0,
        },
    }


def _tool_compute_blast_radius(args: dict[str, Any]) -> dict[str, Any]:
    if "compromised" not in args:
        raise ValueError("Missing required argument: 'compromised'.")
    nodes, _, adjacency = _normalize_graph(args)
    raw_comp = args["compromised"]
    if isinstance(raw_comp, str):
        seeds = [raw_comp.strip()]
    elif isinstance(raw_comp, list):
        seeds = [str(item).strip() for item in raw_comp if str(item).strip()]
    else:
        raise ValueError("'compromised' must be a node string or list of strings.")
    if not seeds:
        raise ValueError("'compromised' must contain at least one node.")
    for seed in seeds:
        nodes.add(seed)

    reached = _reachable_from(seeds, adjacency)
    downstream = sorted(n for n in reached if n not in set(seeds))
    blast_pct = round(100.0 * len(reached) / max(1, len(nodes)), 1)
    severity = "critical" if blast_pct >= 60.0 else ("high" if blast_pct >= 30.0 else ("medium" if blast_pct >= 10.0 else "low"))
    return {
        "compromised": seeds,
        "impacted_downstream": downstream,
        "total_impacted_count": len(reached),
        "total_nodes": len(nodes),
        "blast_radius_pct": blast_pct,
        "severity": severity,
    }


def _tool_rank_trust_bottlenecks(args: dict[str, Any]) -> dict[str, Any]:
    top_k = max(1, int(args.get("top_k", 5)))
    nodes, _, adjacency = _normalize_graph(args)
    roots = _normalize_roots(args.get("roots"), nodes)
    baseline = _reachable_from(roots, adjacency)
    root_set = set(roots)

    findings: list[dict[str, Any]] = []
    for candidate in sorted(nodes - root_set):
        remaining = _reachable_from(roots, adjacency, excluded={candidate})
        dropped = sorted(baseline - remaining)
        if not dropped:
            continue
        findings.append(
            {
                "node": candidate,
                "coverage_drop_count": len(dropped),
                "collateral_nodes": [n for n in dropped if n != candidate],
                "drop_pct": round(100.0 * len(dropped) / max(1, len(baseline)), 1),
            }
        )

    findings.sort(key=lambda item: (-item["coverage_drop_count"], item["node"]))
    return {
        "baseline_verified_count": len(baseline),
        "bottlenecks": findings[:top_k],
        "summary": {
            "total_candidates_with_impact": len(findings),
            "top_bottleneck": findings[0]["node"] if findings else None,
        },
    }


def _tool_render_trust_report(args: dict[str, Any]) -> dict[str, Any]:
    scores = _tool_propagate_trust_scores(args)
    gaps = _tool_detect_unverified_paths(args)
    bottlenecks = _tool_rank_trust_bottlenecks(args)
    title = str(args.get("title") or "Plugin Web-of-Trust Report").strip()

    lines = [
        f"# {title}",
        "",
        f"- Roots: {', '.join(f'`{r}`' for r in scores['roots']) or '_none_'}",
        f"- Trusted coverage: **{scores['summary']['trusted_count']}/{scores['summary']['node_count']}** "
        f"(**{scores['summary']['coverage_pct']}%** at threshold `{scores['min_threshold']}`)",
        f"- Unverified nodes: **{gaps['summary']['unverified_count']}**",
        "",
        "## Node Trust Scores",
        "",
    ]
    for node, score in scores["scores"].items():
        status = "trusted" if score >= scores["min_threshold"] else "untrusted"
        lines.append(f"- `{node}`: `{score:.4f}` ({status})")
    lines.extend(["", "## Top Trust Bottlenecks", ""])
    if bottlenecks["bottlenecks"]:
        for item in bottlenecks["bottlenecks"]:
            lines.append(
                f"- `{item['node']}`: drop **{item['coverage_drop_count']}** nodes ({item['drop_pct']}%)"
            )
    else:
        lines.append("- No single-node trust bottlenecks detected.")
    return {
        "markdown": "\n".join(lines) + "\n",
        "summary": scores["summary"],
        "unverified_count": gaps["summary"]["unverified_count"],
    }


_DISPATCH = {
    "propagate_trust_scores": _tool_propagate_trust_scores,
    "detect_unverified_paths": _tool_detect_unverified_paths,
    "compute_blast_radius": _tool_compute_blast_radius,
    "rank_trust_bottlenecks": _tool_rank_trust_bottlenecks,
    "render_trust_report": _tool_render_trust_report,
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
    parser = argparse.ArgumentParser(prog="plugin-trust-graph")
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
