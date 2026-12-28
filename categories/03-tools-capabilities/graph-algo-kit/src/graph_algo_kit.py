"""Pure-stdlib graph algorithms: BFS/DFS, Dijkstra, toposort, components, bridges, MST, centrality."""

from __future__ import annotations

import argparse
import heapq
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-graph-algo-kit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "traverse_graph",
        "description": "Run BFS or DFS traversal from a source node returning visit order and depths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "array"}},
                "nodes": {"type": "array", "items": {"type": "string"}},
                "source": {"type": "string"},
                "method": {"type": "string", "enum": ["bfs", "dfs"]},
                "directed": {"type": "boolean"},
            },
            "required": ["edges", "source"],
        },
    },
    {
        "name": "shortest_path",
        "description": "Compute Dijkstra shortest path and distance table on non-negative weighted graphs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "array"}},
                "nodes": {"type": "array", "items": {"type": "string"}},
                "source": {"type": "string"},
                "target": {"type": "string"},
                "directed": {"type": "boolean"},
            },
            "required": ["edges", "source"],
        },
    },
    {
        "name": "topological_sort",
        "description": "Compute Kahn topological ordering for a directed graph or detect a cycle.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "array"}},
                "nodes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "components_and_mst",
        "description": "Find connected components, Tarjan bridge edges, and Kruskal MST.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "array"}},
                "nodes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "node_centrality",
        "description": "Compute degree, closeness, and betweenness centrality metrics for graph nodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "array"}},
                "nodes": {"type": "array", "items": {"type": "string"}},
                "directed": {"type": "boolean"},
            },
            "required": ["edges"],
        },
    },
]


def _normalize_edges(
    edges: list[Any],
    nodes: list[str] | None = None,
    allow_negative: bool = True,
) -> tuple[list[str], list[tuple[str, str, float]]]:
    if not isinstance(edges, list):
        raise ValueError("edges must be a list of [u, v] or [u, v, weight] items")
    node_set: set[str] = {str(n) for n in (nodes or [])}
    norm_edges: list[tuple[str, str, float]] = []
    for entry in edges:
        if isinstance(entry, dict):
            u = str(entry["from"])
            v = str(entry["to"])
            w = float(entry.get("weight", 1.0))
        elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
            u = str(entry[0])
            v = str(entry[1])
            w = float(entry[2]) if len(entry) >= 3 else 1.0
        else:
            raise ValueError(f"Invalid edge entry: {entry!r}")
        if not allow_negative and w < 0:
            raise ValueError(f"Negative edge weight {w} not allowed for this algorithm")
        node_set.add(u)
        node_set.add(v)
        norm_edges.append((u, v, w))
    return sorted(node_set), norm_edges


def _build_adj(
    node_list: list[str],
    norm_edges: list[tuple[str, str, float]],
    directed: bool,
) -> dict[str, list[tuple[str, float]]]:
    adj: dict[str, list[tuple[str, float]]] = {n: [] for n in node_list}
    for u, v, w in norm_edges:
        adj[u].append((v, w))
        if not directed:
            adj[v].append((u, w))
    for k in adj:
        adj[k].sort(key=lambda pair: (pair[0], pair[1]))
    return adj


def traverse_graph(
    edges: list[Any],
    source: str,
    nodes: list[str] | None = None,
    method: str = "bfs",
    directed: bool = True,
) -> dict[str, Any]:
    """Run BFS or DFS traversal from source."""
    if method not in ("bfs", "dfs"):
        raise ValueError("method must be 'bfs' or 'dfs'")
    node_list, norm_edges = _normalize_edges(edges, nodes)
    src = str(source)
    if src not in node_list:
        raise ValueError(f"Source node {src!r} not found in graph")
    adj = _build_adj(node_list, norm_edges, directed=directed)

    order: list[str] = []
    parents: dict[str, str | None] = {src: None}
    depths: dict[str, int] = {src: 0}

    if method == "bfs":
        q: deque[str] = deque([src])
        seen = {src}
        while q:
            cur = q.popleft()
            order.append(cur)
            for nxt, _ in adj[cur]:
                if nxt not in seen:
                    seen.add(nxt)
                    parents[nxt] = cur
                    depths[nxt] = depths[cur] + 1
                    q.append(nxt)
    else:
        seen = set()
        stack: list[tuple[str, str | None, int]] = [(src, None, 0)]
        while stack:
            cur, par, dep = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            order.append(cur)
            parents[cur] = par
            depths[cur] = dep
            for nxt, _ in reversed(adj[cur]):
                if nxt not in seen:
                    stack.append((nxt, cur, dep + 1))

    unreachable = [n for n in node_list if n not in seen]
    return {
        "method": method,
        "directed": directed,
        "source": src,
        "visited_count": len(order),
        "order": order,
        "depths": depths,
        "parents": parents,
        "unreachable": unreachable,
    }


def _dijkstra_all(adj: dict[str, list[tuple[str, float]]], source: str) -> tuple[dict[str, float], dict[str, str | None]]:
    dist: dict[str, float] = {source: 0.0}
    parent: dict[str, str | None] = {source: None}
    heap: list[tuple[float, str]] = [(0.0, source)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist.get(u, float("inf")):
            continue
        for v, w in adj[u]:
            nd = d + w
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                parent[v] = u
                heapq.heappush(heap, (nd, v))
    return dist, parent


def shortest_path(
    edges: list[Any],
    source: str,
    target: str | None = None,
    nodes: list[str] | None = None,
    directed: bool = True,
) -> dict[str, Any]:
    """Compute Dijkstra shortest distances and optional path to target."""
    node_list, norm_edges = _normalize_edges(edges, nodes, allow_negative=False)
    src = str(source)
    if src not in node_list:
        raise ValueError(f"Source node {src!r} not found in graph")
    adj = _build_adj(node_list, norm_edges, directed=directed)
    dist, parent = _dijkstra_all(adj, src)
    rounded = {k: round(v, 6) for k, v in sorted(dist.items())}
    out: dict[str, Any] = {"source": src, "directed": directed, "distances": rounded}
    if target is not None:
        tgt = str(target)
        if tgt not in dist:
            out.update({"target": tgt, "reachable": False, "distance": None, "path": []})
        else:
            path: list[str] = []
            cur: str | None = tgt
            while cur is not None:
                path.append(cur)
                cur = parent[cur]
            path.reverse()
            out.update({"target": tgt, "reachable": True, "distance": round(dist[tgt], 6), "path": path})
    return out


def _find_one_cycle(adj: dict[str, list[tuple[str, float]]]) -> list[str]:
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []
    pos: dict[str, int] = {}

    def dfs(u: str) -> list[str] | None:
        state[u] = 1
        pos[u] = len(stack)
        stack.append(u)
        for v, _ in adj[u]:
            st = state.get(v, 0)
            if st == 1:
                return stack[pos[v] :] + [v]
            if st == 0:
                found = dfs(v)
                if found:
                    return found
        stack.pop()
        state[u] = 2
        return None

    for n in sorted(adj.keys()):
        if state.get(n, 0) == 0:
            hit = dfs(n)
            if hit:
                return hit
    return []


def topological_sort(edges: list[Any], nodes: list[str] | None = None) -> dict[str, Any]:
    """Compute Kahn topological ordering for a DAG or extract a cycle."""
    node_list, norm_edges = _normalize_edges(edges, nodes)
    adj = _build_adj(node_list, norm_edges, directed=True)
    indeg: dict[str, int] = {n: 0 for n in node_list}
    for u, v, _ in norm_edges:
        indeg[v] += 1
    heap = [n for n in node_list if indeg[n] == 0]
    heapq.heapify(heap)
    order: list[str] = []
    while heap:
        u = heapq.heappop(heap)
        order.append(u)
        for v, _ in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                heapq.heappush(heap, v)
    is_dag = len(order) == len(node_list)
    return {
        "is_dag": is_dag,
        "node_count": len(node_list),
        "order": order if is_dag else [],
        "cycle": [] if is_dag else _find_one_cycle(adj),
    }


def components_and_mst(edges: list[Any], nodes: list[str] | None = None) -> dict[str, Any]:
    """Compute connected components, Tarjan bridge edges, and Kruskal MST."""
    node_list, norm_edges = _normalize_edges(edges, nodes)
    adj = _build_adj(node_list, norm_edges, directed=False)

    # Connected components
    seen: set[str] = set()
    components: list[list[str]] = []
    for n in node_list:
        if n in seen:
            continue
        comp: list[str] = []
        q = deque([n])
        seen.add(n)
        while q:
            u = q.popleft()
            comp.append(u)
            for v, _ in adj[u]:
                if v not in seen:
                    seen.add(v)
                    q.append(v)
        components.append(sorted(comp))

    # Tarjan bridges (handle parallel edges safely by edge-index)
    indexed_adj: dict[str, list[tuple[str, int]]] = {n: [] for n in node_list}
    for idx, (u, v, _) in enumerate(norm_edges):
        indexed_adj[u].append((v, idx))
        indexed_adj[v].append((u, idx))
    disc: dict[str, int] = {}
    low: dict[str, int] = {}
    bridges: list[list[str]] = []
    timer = 0

    def dfs_bridge(u: str, parent_edge: int) -> None:
        nonlocal timer
        disc[u] = low[u] = timer
        timer += 1
        for v, eidx in indexed_adj[u]:
            if eidx == parent_edge:
                continue
            if v not in disc:
                dfs_bridge(v, eidx)
                low[u] = min(low[u], low[v])
                if low[v] > disc[u]:
                    bridges.append(sorted([u, v]))
            else:
                low[u] = min(low[u], disc[v])

    for n in node_list:
        if n not in disc:
            dfs_bridge(n, -1)

    # Kruskal MST / minimum spanning forest
    uf_parent = {n: n for n in node_list}

    def find(x: str) -> str:
        while uf_parent[x] != x:
            uf_parent[x] = uf_parent[uf_parent[x]]
            x = uf_parent[x]
        return x

    mst_edges: list[dict[str, Any]] = []
    total_weight = 0.0
    for u, v, w in sorted(norm_edges, key=lambda e: (e[2], e[0], e[1])):
        ru, rv = find(u), find(v)
        if ru != rv:
            uf_parent[ru] = rv
            mst_edges.append({"from": u, "to": v, "weight": w})
            total_weight += w

    return {
        "node_count": len(node_list),
        "edge_count": len(norm_edges),
        "component_count": len(components),
        "components": components,
        "bridge_count": len(bridges),
        "bridges": sorted(bridges),
        "is_connected": len(components) <= 1,
        "mst_weight": round(total_weight, 6),
        "mst_edges": mst_edges,
    }


def node_centrality(edges: list[Any], nodes: list[str] | None = None, directed: bool = False) -> dict[str, Any]:
    """Compute degree, closeness, and Brandes betweenness centrality."""
    node_list, norm_edges = _normalize_edges(edges, nodes, allow_negative=False)
    n = len(node_list)
    if n == 0:
        return {"node_count": 0, "centrality": {}, "top_nodes": []}
    adj = _build_adj(node_list, norm_edges, directed=directed)
    denom = max(1, n - 1)
    degree = {u: round(len(adj[u]) / denom, 4) for u in node_list}
    closeness: dict[str, float] = {}
    betweenness: dict[str, float] = {u: 0.0 for u in node_list}

    for s in node_list:
        dist, _ = _dijkstra_all(adj, s)
        reachable = [d for u, d in dist.items() if u != s]
        if reachable and sum(reachable) > 0:
            scale = (len(reachable) / denom) if n > 1 else 1.0
            closeness[s] = round((len(reachable) / sum(reachable)) * scale, 4)
        else:
            closeness[s] = 0.0

        # Unweighted Brandes step for betweenness centrality
        stack: list[str] = []
        preds: dict[str, list[str]] = {v: [] for v in node_list}
        sigma: dict[str, float] = {v: 0.0 for v in node_list}
        sigma[s] = 1.0
        bdist: dict[str, int] = {s: 0}
        q = deque([s])
        while q:
            v = q.popleft()
            stack.append(v)
            for w, _ in adj[v]:
                if w not in bdist:
                    bdist[w] = bdist[v] + 1
                    q.append(w)
                if bdist[w] == bdist[v] + 1:
                    sigma[w] += sigma[v]
                    preds[w].append(v)
        delta = {v: 0.0 for v in node_list}
        while stack:
            w = stack.pop()
            for v in preds[w]:
                if sigma[w] > 0:
                    delta[v] += (sigma[v] / sigma[w]) * (1.0 + delta[w])
            if w != s:
                betweenness[w] += delta[w]

    norm_factor = float((n - 1) * (n - 2)) if n > 2 else 1.0
    bw_norm = {u: round(v / norm_factor, 4) if n > 2 else 0.0 for u, v in betweenness.items()}
    centrality = {
        u: {"degree": degree[u], "closeness": closeness[u], "betweenness": bw_norm[u]}
        for u in node_list
    }
    top_nodes = sorted(node_list, key=lambda u: (bw_norm[u], degree[u], u), reverse=True)
    return {"node_count": n, "directed": directed, "centrality": centrality, "top_nodes": top_nodes[:5]}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "traverse_graph":
            res = traverse_graph(
                edges=args["edges"],
                source=args["source"],
                nodes=args.get("nodes"),
                method=str(args.get("method", "bfs")),
                directed=bool(args.get("directed", True)),
            )
        elif tool_name == "shortest_path":
            res = shortest_path(
                edges=args["edges"],
                source=args["source"],
                target=args.get("target"),
                nodes=args.get("nodes"),
                directed=bool(args.get("directed", True)),
            )
        elif tool_name == "topological_sort":
            res = topological_sort(edges=args["edges"], nodes=args.get("nodes"))
        elif tool_name == "components_and_mst":
            res = components_and_mst(edges=args["edges"], nodes=args.get("nodes"))
        elif tool_name == "node_centrality":
            res = node_centrality(
                edges=args["edges"],
                nodes=args.get("nodes"),
                directed=bool(args.get("directed", False)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Pure-Python graph algorithms toolkit")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
