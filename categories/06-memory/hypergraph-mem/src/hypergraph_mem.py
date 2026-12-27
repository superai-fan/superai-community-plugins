"""Pure-Python Hypergraph n-ary memory store with expansions and hyperpath search."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-hypergraph-mem"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_hypergraph",
        "description": "Index n-ary event hyperedges and return cardinality and incidence summaries.",
        "parameters": {
            "type": "object",
            "properties": {
                "hyperedges": {"type": "array"},
            },
            "required": ["hyperedges"],
        },
    },
    {
        "name": "expand_graph",
        "description": "Convert a hypergraph into a standard graph via clique or star expansion.",
        "parameters": {
            "type": "object",
            "properties": {
                "hyperedges": {"type": "array"},
                "mode": {"type": "string", "default": "clique"},
            },
            "required": ["hyperedges"],
        },
    },
    {
        "name": "cooccurrence_search",
        "description": "Find hyperedges matching seed entities (all/any) and rank co-occurring companions.",
        "parameters": {
            "type": "object",
            "properties": {
                "hyperedges": {"type": "array"},
                "seeds": {"type": "array"},
                "mode": {"type": "string", "default": "all"},
                "top_k": {"type": "integer", "default": 10},
            },
            "required": ["hyperedges", "seeds"],
        },
    },
    {
        "name": "degree_stats",
        "description": "Compute vertex degree distribution, hyperedge arity histogram, and top hub entities.",
        "parameters": {
            "type": "object",
            "properties": {
                "hyperedges": {"type": "array"},
                "top_k": {"type": "integer", "default": 10},
            },
            "required": ["hyperedges"],
        },
    },
    {
        "name": "find_hyperpath",
        "description": "Find shortest hyperpath linking two entities through shared hyperedges.",
        "parameters": {
            "type": "object",
            "properties": {
                "hyperedges": {"type": "array"},
                "source": {"type": "string"},
                "target": {"type": "string"},
            },
            "required": ["hyperedges", "source", "target"],
        },
    },
]


def _load_hypergraph(raw_edges: Any) -> dict[str, Any]:
    if not isinstance(raw_edges, list) or not raw_edges:
        raise ValueError("hyperedges must be a non-empty list")
    edges: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    node_to_edges: dict[str, list[str]] = defaultdict(list)
    edge_by_id: dict[str, dict[str, Any]] = {}

    for idx, raw in enumerate(raw_edges):
        if not isinstance(raw, dict):
            raise ValueError(f"hyperedges[{idx}] must be an object")
        eid = str(raw.get("id", f"he_{idx}")).strip()
        if not eid or eid in seen_ids:
            raise ValueError(f"invalid or duplicate hyperedge id at index {idx}")
        seen_ids.add(eid)
        nodes_raw = raw.get("nodes")
        if not isinstance(nodes_raw, list) or not nodes_raw:
            raise ValueError(f"hyperedges[{idx}].nodes must be a non-empty list")
        nodes = sorted({str(n).strip() for n in nodes_raw if str(n).strip()})
        if not nodes:
            raise ValueError(f"hyperedges[{idx}].nodes contains no valid node names")
        weight = float(raw.get("weight", 1.0))
        if weight < 0.0:
            raise ValueError(f"hyperedges[{idx}].weight must be >= 0")
        entry = {
            "id": eid,
            "label": str(raw.get("label", "event")).strip() or "event",
            "nodes": nodes,
            "weight": round(weight, 4),
        }
        edges.append(entry)
        edge_by_id[eid] = entry
        for node in nodes:
            node_to_edges[node].append(eid)

    return {
        "edges": edges,
        "edge_by_id": edge_by_id,
        "node_to_edges": dict(node_to_edges),
        "nodes": sorted(node_to_edges.keys()),
    }


def _tool_build_hypergraph(args: dict[str, Any]) -> dict[str, Any]:
    hg = _load_hypergraph(args.get("hyperedges"))
    arities = [len(e["nodes"]) for e in hg["edges"]]
    incidences = sum(arities)
    n_nodes = len(hg["nodes"])
    n_edges = len(hg["edges"])
    density = round(incidences / float(max(1, n_nodes * n_edges)), 4)
    return {
        "node_count": n_nodes,
        "hyperedge_count": n_edges,
        "total_incidences": incidences,
        "avg_arity": round(incidences / float(n_edges), 4),
        "max_arity": max(arities),
        "min_arity": min(arities),
        "incidence_density": density,
        "nodes": hg["nodes"],
    }


def _tool_expand_graph(args: dict[str, Any]) -> dict[str, Any]:
    hg = _load_hypergraph(args.get("hyperedges"))
    mode = str(args.get("mode", "clique")).lower()
    if mode == "clique":
        pair_weights: Counter[tuple[str, str]] = Counter()
        pair_events: dict[tuple[str, str], list[str]] = defaultdict(list)
        for edge in hg["edges"]:
            ns = edge["nodes"]
            for i in range(len(ns)):
                for j in range(i + 1, len(ns)):
                    key = (ns[i], ns[j])
                    pair_weights[key] += edge["weight"]
                    pair_events[key].append(edge["id"])
        expanded = [
            {
                "src": a,
                "dst": b,
                "weight": round(w, 4),
                "hyperedge_ids": pair_events[(a, b)],
            }
            for (a, b), w in sorted(pair_weights.items(), key=lambda kv: (-kv[1], kv[0]))
        ]
        return {
            "mode": "clique",
            "node_count": len(hg["nodes"]),
            "hyperedge_count": len(hg["edges"]),
            "expanded_edge_count": len(expanded),
            "expansion_factor": round(len(expanded) / float(len(hg["edges"])), 4),
            "edges": expanded,
        }
    if mode == "star":
        expanded = []
        for edge in hg["edges"]:
            hub = f"__he__:{edge['id']}"
            for node in edge["nodes"]:
                expanded.append({"src": node, "dst": hub, "label": edge["label"], "weight": edge["weight"]})
        return {
            "mode": "star",
            "node_count": len(hg["nodes"]) + len(hg["edges"]),
            "hyperedge_count": len(hg["edges"]),
            "expanded_edge_count": len(expanded),
            "expansion_factor": round(len(expanded) / float(len(hg["edges"])), 4),
            "edges": expanded,
        }
    raise ValueError("mode must be 'clique' or 'star'")


def _tool_cooccurrence_search(args: dict[str, Any]) -> dict[str, Any]:
    hg = _load_hypergraph(args.get("hyperedges"))
    seeds_raw = args.get("seeds")
    if not isinstance(seeds_raw, list) or not seeds_raw:
        raise ValueError("seeds must be a non-empty list")
    seeds = {str(s).strip() for s in seeds_raw if str(s).strip()}
    if not seeds:
        raise ValueError("seeds contains no valid node names")
    mode = str(args.get("mode", "all")).lower()
    if mode not in ("all", "any"):
        raise ValueError("mode must be 'all' or 'any'")
    top_k = max(1, int(args.get("top_k", 10)))

    matched_edges: list[dict[str, Any]] = []
    companion_score: Counter[str] = Counter()
    companion_hits: Counter[str] = Counter()
    for edge in hg["edges"]:
        node_set = set(edge["nodes"])
        is_hit = seeds.issubset(node_set) if mode == "all" else bool(seeds & node_set)
        if is_hit:
            matched_edges.append(edge)
            for other in node_set - seeds:
                companion_score[other] += edge["weight"]
                companion_hits[other] += 1

    companions = [
        {
            "entity": ent,
            "cooccurrence_count": companion_hits[ent],
            "weighted_score": round(score, 4),
        }
        for ent, score in sorted(companion_score.items(), key=lambda kv: (-kv[1], -companion_hits[kv[0]], kv[0]))
    ]
    return {
        "seeds": sorted(seeds),
        "mode": mode,
        "matched_hyperedge_count": len(matched_edges),
        "matched_hyperedges": matched_edges,
        "companions": companions[:top_k],
    }


def _tool_degree_stats(args: dict[str, Any]) -> dict[str, Any]:
    hg = _load_hypergraph(args.get("hyperedges"))
    top_k = max(1, int(args.get("top_k", 10)))
    degrees = {node: len(eids) for node, eids in hg["node_to_edges"].items()}
    deg_hist = Counter(degrees.values())
    arity_hist = Counter(len(e["nodes"]) for e in hg["edges"])
    hubs = [
        {"entity": n, "degree": d}
        for n, d in sorted(degrees.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
    ]
    avg_deg = round(sum(degrees.values()) / float(max(1, len(degrees))), 4)
    return {
        "node_count": len(hg["nodes"]),
        "hyperedge_count": len(hg["edges"]),
        "avg_vertex_degree": avg_deg,
        "max_vertex_degree": max(degrees.values(), default=0),
        "degree_histogram": {str(k): v for k, v in sorted(deg_hist.items())},
        "arity_histogram": {str(k): v for k, v in sorted(arity_hist.items())},
        "top_hubs": hubs,
    }


def _tool_find_hyperpath(args: dict[str, Any]) -> dict[str, Any]:
    hg = _load_hypergraph(args.get("hyperedges"))
    source = str(args.get("source", "")).strip()
    target = str(args.get("target", "")).strip()
    if not source or not target:
        raise ValueError("source and target must be non-empty")
    if source not in hg["node_to_edges"] or target not in hg["node_to_edges"]:
        return {"source": source, "target": target, "found": False, "hops": 0, "path": []}
    if source == target:
        return {"source": source, "target": target, "found": True, "hops": 0, "path": [{"entity": source}]}

    queue: deque[tuple[str, list[dict[str, Any]]]] = deque([(source, [])])
    visited_nodes = {source}
    visited_edges: set[str] = set()
    while queue:
        cur, path = queue.popleft()
        for eid in sorted(hg["node_to_edges"].get(cur, [])):
            if eid in visited_edges:
                continue
            visited_edges.add(eid)
            edge = hg["edge_by_id"][eid]
            for nxt in edge["nodes"]:
                if nxt in visited_nodes:
                    continue
                step = {"from": cur, "hyperedge_id": eid, "label": edge["label"], "to": nxt}
                nxt_path = path + [step]
                if nxt == target:
                    return {
                        "source": source,
                        "target": target,
                        "found": True,
                        "hops": len(nxt_path),
                        "path": nxt_path,
                    }
                visited_nodes.add(nxt)
                queue.append((nxt, nxt_path))
    return {"source": source, "target": target, "found": False, "hops": 0, "path": []}


_HANDLERS = {
    "build_hypergraph": _tool_build_hypergraph,
    "expand_graph": _tool_expand_graph,
    "cooccurrence_search": _tool_cooccurrence_search,
    "degree_stats": _tool_degree_stats,
    "find_hyperpath": _tool_find_hyperpath,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hypergraph N-Ary Memory Store CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
