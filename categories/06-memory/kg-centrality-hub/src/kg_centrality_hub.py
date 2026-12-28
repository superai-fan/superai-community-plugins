"""Pure-Python KG centrality suite: Brandes, Closeness, Eigenvector, Katz, k-Core."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-kg-centrality-hub"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "betweenness_centrality",
        "description": "Compute exact Brandes betweenness centrality (directed or undirected).",
        "parameters": {
            "type": "object",
            "properties": {
                "edges": {"type": "array"},
                "directed": {"type": "boolean", "default": False},
                "normalized": {"type": "boolean", "default": True},
                "top_k": {"type": "integer", "default": 10},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "closeness_centrality",
        "description": "Compute Wasserman-Faust closeness centrality safe for disconnected graphs.",
        "parameters": {
            "type": "object",
            "properties": {
                "edges": {"type": "array"},
                "directed": {"type": "boolean", "default": False},
                "top_k": {"type": "integer", "default": 10},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "eigenvector_katz",
        "description": "Compute power-iteration eigenvector and Katz centralities with convergence residual.",
        "parameters": {
            "type": "object",
            "properties": {
                "edges": {"type": "array"},
                "directed": {"type": "boolean", "default": False},
                "alpha": {"type": "number", "default": 0.1},
                "beta": {"type": "number", "default": 1.0},
                "max_iter": {"type": "integer", "default": 100},
                "top_k": {"type": "integer", "default": 10},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "k_core_decomposition",
        "description": "Run exact undirected k-core peeling returning core numbers, degeneracy, and shells.",
        "parameters": {
            "type": "object",
            "properties": {
                "edges": {"type": "array"},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "hub_leaderboard",
        "description": "Combine betweenness, closeness, eigenvector, Katz, and k-core into one hub leaderboard.",
        "parameters": {
            "type": "object",
            "properties": {
                "edges": {"type": "array"},
                "directed": {"type": "boolean", "default": False},
                "top_k": {"type": "integer", "default": 10},
            },
            "required": ["edges"],
        },
    },
]


def _build_graph(edges_raw: Any, directed: bool) -> tuple[list[str], dict[str, list[str]], dict[str, list[str]]]:
    if not isinstance(edges_raw, list) or not edges_raw:
        raise ValueError("edges must be a non-empty list")
    nodes: set[str] = set()
    out_adj: dict[str, set[str]] = defaultdict(set)
    in_adj: dict[str, set[str]] = defaultdict(set)

    for idx, raw in enumerate(edges_raw):
        if isinstance(raw, list) and len(raw) >= 2:
            u, v = str(raw[0]).strip(), str(raw[1]).strip()
        elif isinstance(raw, dict):
            u = str(raw.get("src", raw.get("s", ""))).strip()
            v = str(raw.get("dst", raw.get("o", ""))).strip()
        else:
            raise ValueError(f"edges[{idx}] must be [src, dst] or {{src, dst}}")
        if not u or not v:
            raise ValueError(f"edges[{idx}] missing src or dst")
        nodes.add(u)
        nodes.add(v)
        if u == v:
            continue
        out_adj[u].add(v)
        in_adj[v].add(u)
        if not directed:
            out_adj[v].add(u)
            in_adj[u].add(v)

    node_list = sorted(nodes)
    return (
        node_list,
        {n: sorted(out_adj.get(n, set())) for n in node_list},
        {n: sorted(in_adj.get(n, set())) for n in node_list},
    )


def _brandes(nodes: list[str], adj: dict[str, list[str]], directed: bool, normalized: bool) -> dict[str, float]:
    cb: dict[str, float] = {n: 0.0 for n in nodes}
    for s in nodes:
        stack: list[str] = []
        pred: dict[str, list[str]] = {n: [] for n in nodes}
        sigma: dict[str, float] = {n: 0.0 for n in nodes}
        sigma[s] = 1.0
        dist: dict[str, int] = {n: -1 for n in nodes}
        dist[s] = 0
        queue: deque[str] = deque([s])
        while queue:
            v = queue.popleft()
            stack.append(v)
            dv = dist[v]
            for w in adj[v]:
                if dist[w] < 0:
                    queue.append(w)
                    dist[w] = dv + 1
                if dist[w] == dv + 1:
                    sigma[w] += sigma[v]
                    pred[w].append(v)
        delta: dict[str, float] = {n: 0.0 for n in nodes}
        while stack:
            w = stack.pop()
            for v in pred[w]:
                delta[v] += (sigma[v] / max(1e-12, sigma[w])) * (1.0 + delta[w])
            if w != s:
                cb[w] += delta[w]

    n = len(nodes)
    scale = 1.0
    if normalized and n > 2:
        scale = 1.0 / ((n - 1) * (n - 2)) if directed else 2.0 / ((n - 1) * (n - 2))
    elif not directed:
        scale = 0.5
    return {k: round(v * scale, 6) for k, v in cb.items()}


def _closeness(nodes: list[str], adj: dict[str, list[str]]) -> dict[str, float]:
    n = len(nodes)
    scores: dict[str, float] = {}
    for s in nodes:
        dist = {s: 0}
        queue: deque[str] = deque([s])
        while queue:
            v = queue.popleft()
            for w in adj[v]:
                if w not in dist:
                    dist[w] = dist[v] + 1
                    queue.append(w)
        reach = len(dist) - 1
        sum_d = sum(dist.values())
        if reach > 0 and sum_d > 0 and n > 1:
            wf = (reach / float(n - 1)) * (reach / float(sum_d))
            scores[s] = round(wf, 6)
        else:
            scores[s] = 0.0
    return scores


def _eigenvector_and_katz(
    nodes: list[str],
    in_adj: dict[str, list[str]],
    alpha: float,
    beta: float,
    max_iter: int,
) -> tuple[dict[str, float], dict[str, float], float]:
    n = len(nodes)
    if n == 0:
        return {}, {}, 0.0
    x = {u: 1.0 / math.sqrt(n) for u in nodes}
    err = 0.0
    for _ in range(max_iter):
        nxt = {u: sum(x[v] for v in in_adj[u]) for u in nodes}
        norm = math.sqrt(sum(v * v for v in nxt.values()))
        if norm <= 1e-12:
            x = {u: 0.0 for u in nodes}
            err = 0.0
            break
        nxt = {u: v / norm for u, v in nxt.items()}
        err = sum(abs(nxt[u] - x[u]) for u in nodes)
        x = nxt
        if err < 1e-7:
            break

    k_vec = {u: beta for u in nodes}
    for _ in range(max_iter):
        nxt_k = {u: alpha * sum(k_vec[v] for v in in_adj[u]) + beta for u in nodes}
        k_err = sum(abs(nxt_k[u] - k_vec[u]) for u in nodes)
        k_vec = nxt_k
        if k_err < 1e-7:
            break
    k_norm = math.sqrt(sum(v * v for v in k_vec.values()))
    if k_norm > 1e-12:
        k_vec = {u: v / k_norm for u, v in k_vec.items()}
    return (
        {u: round(v, 6) for u, v in x.items()},
        {u: round(v, 6) for u, v in k_vec.items()},
        round(err, 8),
    )


def _k_core(edges_raw: Any) -> dict[str, Any]:
    nodes, adj, _ = _build_graph(edges_raw, directed=False)
    deg = {u: len(adj[u]) for u in nodes}
    core: dict[str, int] = {}
    removed: set[str] = set()
    cur_k = 0
    while len(removed) < len(nodes):
        rem_nodes = [u for u in nodes if u not in removed]
        min_deg = min(deg[u] for u in rem_nodes)
        if min_deg > cur_k:
            cur_k = min_deg
        changed = True
        while changed:
            changed = False
            for u in list(rem_nodes):
                if u not in removed and deg[u] <= cur_k:
                    removed.add(u)
                    core[u] = cur_k
                    changed = True
                    for w in adj[u]:
                        if w not in removed:
                            deg[w] -= 1
    shells: dict[int, list[str]] = defaultdict(list)
    for u, c in core.items():
        shells[c].append(u)
    k_max = max(core.values(), default=0)
    return {
        "node_count": len(nodes),
        "degeneracy": k_max,
        "core_numbers": dict(sorted(core.items())),
        "shells": {str(k): sorted(v) for k, v in sorted(shells.items())},
        "max_core_nodes": sorted(shells.get(k_max, [])),
    }


def _top_rows(scores: dict[str, float], top_k: int) -> list[dict[str, Any]]:
    return [
        {"entity": u, "score": s}
        for u, s in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
    ]


def _tool_betweenness(args: dict[str, Any]) -> dict[str, Any]:
    directed = bool(args.get("directed", False))
    normalized = bool(args.get("normalized", True))
    top_k = max(1, int(args.get("top_k", 10)))
    nodes, adj, _ = _build_graph(args.get("edges"), directed)
    scores = _brandes(nodes, adj, directed, normalized)
    return {"node_count": len(nodes), "directed": directed, "top": _top_rows(scores, top_k), "scores": scores}


def _tool_closeness(args: dict[str, Any]) -> dict[str, Any]:
    directed = bool(args.get("directed", False))
    top_k = max(1, int(args.get("top_k", 10)))
    nodes, adj, _ = _build_graph(args.get("edges"), directed)
    scores = _closeness(nodes, adj)
    return {"node_count": len(nodes), "directed": directed, "top": _top_rows(scores, top_k), "scores": scores}


def _tool_eigenvector_katz(args: dict[str, Any]) -> dict[str, Any]:
    directed = bool(args.get("directed", False))
    alpha = float(args.get("alpha", 0.1))
    beta = float(args.get("beta", 1.0))
    max_iter = max(10, int(args.get("max_iter", 100)))
    top_k = max(1, int(args.get("top_k", 10)))
    if not (0.0 < alpha < 1.0):
        raise ValueError("alpha must be in (0, 1)")
    nodes, _, in_adj = _build_graph(args.get("edges"), directed)
    ev, katz, residual = _eigenvector_and_katz(nodes, in_adj, alpha, beta, max_iter)
    return {
        "node_count": len(nodes),
        "alpha": alpha,
        "residual": residual,
        "top_eigenvector": _top_rows(ev, top_k),
        "top_katz": _top_rows(katz, top_k),
    }


def _tool_k_core(args: dict[str, Any]) -> dict[str, Any]:
    return _k_core(args.get("edges"))


def _tool_hub_leaderboard(args: dict[str, Any]) -> dict[str, Any]:
    edges = args.get("edges")
    directed = bool(args.get("directed", False))
    top_k = max(1, int(args.get("top_k", 10)))
    nodes, adj, in_adj = _build_graph(edges, directed)
    bc = _brandes(nodes, adj, directed, True)
    cc = _closeness(nodes, adj)
    ev, kz, _ = _eigenvector_and_katz(nodes, in_adj, 0.1, 1.0, 100)
    core_map = _k_core(edges)["core_numbers"]

    rows = []
    for u in nodes:
        composite = round(0.35 * bc[u] + 0.25 * cc[u] + 0.25 * ev[u] + 0.15 * kz[u], 6)
        rows.append({
            "entity": u,
            "composite_score": composite,
            "betweenness": bc[u],
            "closeness": cc[u],
            "eigenvector": ev[u],
            "katz": kz[u],
            "core_number": core_map[u],
        })
    rows.sort(key=lambda r: (-r["composite_score"], -r["core_number"], r["entity"]))
    return {"node_count": len(nodes), "directed": directed, "leaderboard": rows[:top_k]}


_HANDLERS = {
    "betweenness_centrality": _tool_betweenness,
    "closeness_centrality": _tool_closeness,
    "eigenvector_katz": _tool_eigenvector_katz,
    "k_core_decomposition": _tool_k_core,
    "hub_leaderboard": _tool_hub_leaderboard,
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
    parser = argparse.ArgumentParser(description="KG Centrality & k-Core Suite CLI")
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
