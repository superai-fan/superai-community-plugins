"""Pure-stdlib knowledge-graph traversal and associative recall engine."""

from __future__ import annotations

import argparse
import heapq
import json
import sys
from collections import Counter, defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-graph-path-recall"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "shortest_path",
        "description": "Find shortest path between two graph nodes using BFS or weighted Dijkstra traversal.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "source": {"type": "string"},
                "target": {"type": "string"},
                "directed": {"type": "boolean"},
                "weighted": {"type": "boolean"},
                "max_hops": {"type": "integer"},
            },
            "required": ["edges", "source", "target"],
        },
    },
    {
        "name": "spreading_activation",
        "description": "Run Personalized PageRank-lite spreading activation from seed nodes for associative recall.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "seeds": {"type": "array", "items": {"type": "string"}},
                "seed_weights": {"type": "object"},
                "directed": {"type": "boolean"},
                "damping": {"type": "number"},
                "iterations": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
            "required": ["edges", "seeds"],
        },
    },
    {
        "name": "extract_subgraph",
        "description": "Extract a k-hop neighborhood subgraph around seed nodes with optional relation filtering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "seeds": {"type": "array", "items": {"type": "string"}},
                "hops": {"type": "integer"},
                "directed": {"type": "boolean"},
                "relations": {"type": "array", "items": {"type": "string"}},
                "max_nodes": {"type": "integer"},
            },
            "required": ["edges", "seeds"],
        },
    },
    {
        "name": "rank_hubs_bridges",
        "description": "Rank hub nodes by degree centrality and identify articulation/bridge nodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "graph_summary",
        "description": "Compute graph node/edge counts, density, relation distribution, and component summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "nodes": {"type": "array", "items": {"type": "string"}},
                "directed": {"type": "boolean"},
            },
            "required": ["edges"],
        },
    },
]


def _normalize_edges(
    edges: list[dict[str, Any]],
    relations: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Validate and normalize edge dictionaries."""
    if not isinstance(edges, list):
        raise ValueError("edges must be a list")
    allowed = {str(r).strip().lower() for r in (relations or []) if str(r).strip()}
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(edges):
        if not isinstance(raw, dict):
            raise ValueError(f"Edge at index {idx} must be an object")
        src = str(raw.get("src", raw.get("source", ""))).strip()
        dst = str(raw.get("dst", raw.get("target", ""))).strip()
        if not src or not dst:
            raise ValueError(f"Edge at index {idx} requires non-empty src and dst")
        rel = str(raw.get("rel", raw.get("relation", "related")) or "related").strip().lower()
        if allowed and rel not in allowed:
            continue
        weight = float(raw.get("weight", 1.0))
        if weight <= 0.0:
            raise ValueError(f"Edge at index {idx} weight must be positive")
        out.append({"src": src, "dst": dst, "rel": rel, "weight": weight})
    return out


def _build_adj(
    norm_edges: list[dict[str, Any]],
    directed: bool = False,
) -> tuple[dict[str, list[tuple[str, str, float]]], set[str]]:
    """Build adjacency lists and node set."""
    adj: dict[str, list[tuple[str, str, float]]] = defaultdict(list)
    nodes: set[str] = set()
    for e in norm_edges:
        s, d, r, w = e["src"], e["dst"], e["rel"], e["weight"]
        nodes.add(s)
        nodes.add(d)
        adj[s].append((d, r, w))
        if not directed and s != d:
            adj[d].append((s, r, w))
    for k in list(adj.keys()):
        adj[k].sort(key=lambda item: (item[0], item[1]))
    return adj, nodes


def shortest_path(
    edges: list[dict[str, Any]],
    source: str,
    target: str,
    directed: bool = False,
    weighted: bool = False,
    max_hops: int = 12,
) -> dict[str, Any]:
    """Find shortest path via BFS or Dijkstra with optional hop limit."""
    if max_hops < 1:
        raise ValueError("max_hops must be positive")
    src = str(source).strip()
    tgt = str(target).strip()
    norm = _normalize_edges(edges)
    adj, nodes = _build_adj(norm, directed=directed)
    if src not in nodes or tgt not in nodes:
        return {"found": False, "source": src, "target": tgt, "path": [], "edges": [], "hops": None, "total_cost": None}
    if src == tgt:
        return {"found": True, "source": src, "target": tgt, "path": [src], "edges": [], "hops": 0, "total_cost": 0.0}

    if not weighted:
        queue: deque[tuple[str, list[str], list[dict[str, Any]]]] = deque([(src, [src], [])])
        visited = {src}
        while queue:
            cur, path, trail = queue.popleft()
            if len(trail) >= max_hops:
                continue
            for nxt, rel, w in adj.get(cur, []):
                if nxt in visited:
                    continue
                new_trail = trail + [{"src": cur, "dst": nxt, "rel": rel, "weight": w}]
                new_path = path + [nxt]
                if nxt == tgt:
                    return {
                        "found": True,
                        "source": src,
                        "target": tgt,
                        "path": new_path,
                        "edges": new_trail,
                        "hops": len(new_trail),
                        "total_cost": round(sum(e["weight"] for e in new_trail), 4),
                    }
                visited.add(nxt)
                queue.append((nxt, new_path, new_trail))
        return {"found": False, "source": src, "target": tgt, "path": [], "edges": [], "hops": None, "total_cost": None}

    heap: list[tuple[float, int, str, list[str], list[dict[str, Any]]]] = [(0.0, 0, src, [src], [])]
    best_dist: dict[str, float] = {src: 0.0}
    while heap:
        cost, hops, cur, path, trail = heapq.heappop(heap)
        if cur == tgt:
            return {
                "found": True,
                "source": src,
                "target": tgt,
                "path": path,
                "edges": trail,
                "hops": hops,
                "total_cost": round(cost, 4),
            }
        if hops >= max_hops or cost > best_dist.get(cur, float("inf")):
            continue
        for nxt, rel, w in adj.get(cur, []):
            nc = cost + w
            if nc < best_dist.get(nxt, float("inf")):
                best_dist[nxt] = nc
                heapq.heappush(heap, (nc, hops + 1, nxt, path + [nxt], trail + [{"src": cur, "dst": nxt, "rel": rel, "weight": w}]))
    return {"found": False, "source": src, "target": tgt, "path": [], "edges": [], "hops": None, "total_cost": None}


def spreading_activation(
    edges: list[dict[str, Any]],
    seeds: list[str],
    seed_weights: dict[str, float] | None = None,
    directed: bool = False,
    damping: float = 0.85,
    iterations: int = 20,
    top_k: int = 10,
) -> dict[str, Any]:
    """Run Personalized PageRank-lite spreading activation from seed nodes."""
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("seeds must be a non-empty list")
    if not (0.0 < damping < 1.0):
        raise ValueError("damping must be strictly between 0 and 1")
    if iterations < 1 or iterations > 200:
        raise ValueError("iterations must be between 1 and 200")
    norm = _normalize_edges(edges)
    adj, nodes = _build_adj(norm, directed=directed)
    if not nodes:
        return {"seed_count": 0, "iterations": iterations, "ranked": []}

    raw_p: dict[str, float] = {}
    for s in seeds:
        sid = str(s).strip()
        if sid in nodes:
            w = max(0.0, float((seed_weights or {}).get(sid, 1.0)))
            if w > 0.0:
                raw_p[sid] = raw_p.get(sid, 0.0) + w
    if not raw_p:
        raise ValueError("None of the seed nodes exist in the graph")
    p_total = sum(raw_p.values())
    personal = {k: v / p_total for k, v in raw_p.items()}
    scores = {n: personal.get(n, 0.0) for n in nodes}

    out_weight_sum = {
        n: sum(w for _, _, w in adj.get(n, []))
        for n in nodes
    }
    for _ in range(iterations):
        nxt_scores = {n: (1.0 - damping) * personal.get(n, 0.0) for n in nodes}
        dangling_mass = 0.0
        for n in nodes:
            wsum = out_weight_sum[n]
            if wsum == 0.0:
                dangling_mass += scores[n]
                continue
            for dst, _, w in adj.get(n, []):
                nxt_scores[dst] += damping * scores[n] * (w / wsum)
        if dangling_mass > 0.0:
            for sid, pw in personal.items():
                nxt_scores[sid] += damping * dangling_mass * pw
        scores = nxt_scores

    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[: max(1, int(top_k))]
    return {
        "damping": damping,
        "iterations": iterations,
        "directed": directed,
        "seed_nodes": sorted(personal.keys()),
        "ranked": [
            {"rank": i, "node": n, "score": round(sc, 6), "is_seed": n in personal}
            for i, (n, sc) in enumerate(ordered, start=1)
        ],
    }


def extract_subgraph(
    edges: list[dict[str, Any]],
    seeds: list[str],
    hops: int = 2,
    directed: bool = False,
    relations: list[str] | None = None,
    max_nodes: int = 50,
) -> dict[str, Any]:
    """Extract a k-hop neighborhood subgraph around seed nodes."""
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("seeds must be a non-empty list")
    if hops < 0 or max_nodes < 1:
        raise ValueError("hops must be >= 0 and max_nodes >= 1")
    norm = _normalize_edges(edges, relations=relations)
    adj, all_nodes = _build_adj(norm, directed=directed)
    visited: dict[str, int] = {}
    queue: deque[tuple[str, int]] = deque()
    for s in seeds:
        sid = str(s).strip()
        if sid in all_nodes and sid not in visited and len(visited) < max_nodes:
            visited[sid] = 0
            queue.append((sid, 0))
    while queue and len(visited) < max_nodes:
        cur, dist = queue.popleft()
        if dist >= hops:
            continue
        for nxt, _, _ in adj.get(cur, []):
            if nxt not in visited:
                if len(visited) >= max_nodes:
                    break
                visited[nxt] = dist + 1
                queue.append((nxt, dist + 1))

    node_set = set(visited.keys())
    sub_edges = [e for e in norm if e["src"] in node_set and e["dst"] in node_set]
    return {
        "hops": hops,
        "node_count": len(node_set),
        "edge_count": len(sub_edges),
        "nodes": [{"id": n, "distance": visited[n]} for n in sorted(node_set, key=lambda x: (visited[x], x))],
        "edges": sub_edges,
    }


def _find_articulation_points(adj: dict[str, list[tuple[str, str, float]]], nodes: set[str]) -> list[str]:
    """Tarjan DFS articulation-point detector on undirected graph."""
    disc: dict[str, int] = {}
    low: dict[str, int] = {}
    parent: dict[str, str | None] = {}
    ap: set[str] = set()
    timer = [0]

    def dfs(u: str) -> None:
        children = 0
        disc[u] = low[u] = timer[0]
        timer[0] += 1
        seen_nbrs: set[str] = set()
        for v, _, _ in adj.get(u, []):
            if v in seen_nbrs or v == u:
                continue
            seen_nbrs.add(v)
            if v not in disc:
                parent[v] = u
                children += 1
                dfs(v)
                low[u] = min(low[u], low[v])
                if parent.get(u) is None and children > 1:
                    ap.add(u)
                if parent.get(u) is not None and low[v] >= disc[u]:
                    ap.add(u)
            elif v != parent.get(u):
                low[u] = min(low[u], disc[v])

    for n in sorted(nodes):
        if n not in disc:
            parent[n] = None
            dfs(n)
    return sorted(ap)


def rank_hubs_bridges(edges: list[dict[str, Any]], top_k: int = 10) -> dict[str, Any]:
    """Rank hub nodes by degree centrality and find bridge/articulation nodes."""
    norm = _normalize_edges(edges)
    adj, nodes = _build_adj(norm, directed=False)
    denom = max(1, len(nodes) - 1)
    bridges = set(_find_articulation_points(adj, nodes))
    rows = []
    for n in nodes:
        nbrs = {dst for dst, _, _ in adj.get(n, []) if dst != n}
        deg = len(nbrs)
        rows.append({
            "node": n,
            "degree": deg,
            "degree_centrality": round(deg / denom, 4),
            "is_bridge": n in bridges,
        })
    rows.sort(key=lambda r: (-r["degree"], not r["is_bridge"], r["node"]))
    return {
        "node_count": len(nodes),
        "bridge_count": len(bridges),
        "bridge_nodes": sorted(bridges),
        "top_hubs": rows[: max(1, int(top_k))],
    }


def graph_summary(
    edges: list[dict[str, Any]],
    nodes: list[str] | None = None,
    directed: bool = False,
) -> dict[str, Any]:
    """Summarize graph size, density, relation counts, and connected components."""
    norm = _normalize_edges(edges)
    adj, edge_nodes = _build_adj(norm, directed=False)
    all_nodes = set(edge_nodes).union(str(n).strip() for n in (nodes or []) if str(n).strip())
    n = len(all_nodes)
    e = len(norm)
    max_edges = (n * (n - 1)) if directed else (n * (n - 1) // 2)
    density = (e / max_edges) if max_edges > 0 else 0.0
    rel_counts = Counter(item["rel"] for item in norm)

    seen: set[str] = set()
    components = 0
    for node in sorted(all_nodes):
        if node in seen:
            continue
        components += 1
        stack = [node]
        seen.add(node)
        while stack:
            cur = stack.pop()
            for nxt, _, _ in adj.get(cur, []):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)

    isolated = sorted(all_nodes - edge_nodes)
    return {
        "node_count": n,
        "edge_count": e,
        "directed": directed,
        "density": round(density, 5),
        "component_count": components,
        "isolated_nodes": isolated,
        "relation_counts": dict(sorted(rel_counts.items())),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "shortest_path":
            result = shortest_path(
                args["edges"],
                args["source"],
                args["target"],
                directed=bool(args.get("directed", False)),
                weighted=bool(args.get("weighted", False)),
                max_hops=int(args.get("max_hops", 12)),
            )
        elif tool_name == "spreading_activation":
            result = spreading_activation(
                args["edges"],
                args["seeds"],
                seed_weights=args.get("seed_weights"),
                directed=bool(args.get("directed", False)),
                damping=float(args.get("damping", 0.85)),
                iterations=int(args.get("iterations", 20)),
                top_k=int(args.get("top_k", 10)),
            )
        elif tool_name == "extract_subgraph":
            result = extract_subgraph(
                args["edges"],
                args["seeds"],
                hops=int(args.get("hops", 2)),
                directed=bool(args.get("directed", False)),
                relations=args.get("relations"),
                max_nodes=int(args.get("max_nodes", 50)),
            )
        elif tool_name == "rank_hubs_bridges":
            result = rank_hubs_bridges(args["edges"], top_k=int(args.get("top_k", 10)))
        elif tool_name == "graph_summary":
            result = graph_summary(
                args["edges"],
                nodes=args.get("nodes"),
                directed=bool(args.get("directed", False)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Knowledge-graph path recall engine")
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
