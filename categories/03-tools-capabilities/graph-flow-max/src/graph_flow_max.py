"""Pure-Python max-flow, min-cut, and min-cost flow network optimizer."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import deque
from typing import Any, Sequence

PLUGIN_ID = "superai-graph-flow-max"
EPS = 1e-12

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "max_flow",
        "description": "Compute maximum s-t flow using Edmonds-Karp or Dinic algorithm.",
        "input_schema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "sink": {"type": "string"},
                "edges": {"type": "array", "description": "Objects with from, to, capacity."},
                "algorithm": {"type": "string", "enum": ["edmonds_karp", "dinic"], "default": "edmonds_karp"},
            },
            "required": ["source", "sink", "edges"],
        },
    },
    {
        "name": "min_cut",
        "description": "Compute minimum s-t cut node partitions and bottleneck cut edges.",
        "input_schema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "sink": {"type": "string"},
                "edges": {"type": "array"},
            },
            "required": ["source", "sink", "edges"],
        },
    },
    {
        "name": "min_cost_flow",
        "description": "Solve minimum-cost maximum flow (or up to target_flow) via successive shortest paths.",
        "input_schema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "sink": {"type": "string"},
                "edges": {"type": "array", "description": "Objects with from, to, capacity, cost."},
                "target_flow": {"type": "number"},
            },
            "required": ["source", "sink", "edges"],
        },
    },
    {
        "name": "multi_source_flow",
        "description": "Compute maximum throughput across multiple sources and sinks.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sources": {"type": "array", "description": "List of node names or {node, supply}."},
                "sinks": {"type": "array", "description": "List of node names or {node, demand}."},
                "edges": {"type": "array"},
            },
            "required": ["sources", "sinks", "edges"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_num(val: Any, label: str, allow_neg: bool = False) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{label} must be numeric")
    fv = float(val)
    if not math.isfinite(fv) or (not allow_neg and fv < 0):
        raise ValueError(f"{label} must be finite" + ("" if allow_neg else " and >= 0"))
    return fv


def _parse_edges(raw_edges: Any, need_cost: bool = False) -> list[dict[str, Any]]:
    if not isinstance(raw_edges, list):
        raise ValueError("edges must be a list of objects")
    edges: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_edges):
        if not isinstance(item, dict):
            raise ValueError(f"edges[{idx}] must be an object")
        u = item.get("from")
        v = item.get("to")
        if u is None or v is None:
            raise ValueError(f"edges[{idx}] requires 'from' and 'to'")
        cap = _parse_num(item.get("capacity"), f"edges[{idx}].capacity", allow_neg=False)
        cost = _parse_num(item.get("cost", 0.0), f"edges[{idx}].cost", allow_neg=True) if need_cost else 0.0
        edges.append({"u": str(u), "v": str(v), "cap": cap, "cost": cost})
    return edges


class _ResidualGraph:
    def __init__(self, nodes: list[str], edges: Sequence[dict[str, Any]]) -> None:
        self.nodes = nodes
        self.idx = {name: i for i, name in enumerate(nodes)}
        self.n = len(nodes)
        # Each adj entry: [to, rev_idx, cap, cost, orig_cap, is_forward]
        self.adj: list[list[list[Any]]] = [[] for _ in range(self.n)]
        self.orig_refs: list[tuple[int, int, str, str, float, float]] = []
        for e in edges:
            u = self.idx[e["u"]]
            v = self.idx[e["v"]]
            cap = float(e["cap"])
            cost = float(e["cost"])
            fwd_pos = len(self.adj[u])
            rev_pos = len(self.adj[v])
            self.adj[u].append([v, rev_pos, cap, cost, cap, True])
            self.adj[v].append([u, fwd_pos, 0.0, -cost, 0.0, False])
            self.orig_refs.append((u, fwd_pos, e["u"], e["v"], cap, cost))

    def edge_flows(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for u, pos, uname, vname, cap, cost in self.orig_refs:
            rem = self.adj[u][pos][2]
            flow = max(0.0, cap - rem)
            util = (flow / cap) if cap > EPS else 0.0
            out.append(
                {
                    "from": uname,
                    "to": vname,
                    "capacity": round(cap, 9),
                    "flow": round(flow, 9),
                    "utilization": round(util, 6),
                    "cost": round(cost, 9),
                }
            )
        return out

    def reachable_from(self, s_idx: int) -> set[int]:
        seen = {s_idx}
        q: deque[int] = deque([s_idx])
        while q:
            u = q.popleft()
            for v, _, cap, _, _, _ in self.adj[u]:
                if cap > EPS and v not in seen:
                    seen.add(v)
                    q.append(v)
        return seen


def _collect_nodes(edges: Sequence[dict[str, Any]], extra: Sequence[str]) -> list[str]:
    nodes_set = set(extra)
    for e in edges:
        nodes_set.add(e["u"])
        nodes_set.add(e["v"])
    return sorted(nodes_set)


def _edmonds_karp(g: _ResidualGraph, s: int, t: int) -> tuple[float, list[dict[str, Any]]]:
    total = 0.0
    paths: list[dict[str, Any]] = []
    while True:
        parent: list[tuple[int, int] | None] = [None] * g.n
        parent[s] = (s, -1)
        q: deque[int] = deque([s])
        while q and parent[t] is None:
            u = q.popleft()
            for pos, (v, _, cap, _, _, _) in enumerate(g.adj[u]):
                if cap > EPS and parent[v] is None:
                    parent[v] = (u, pos)
                    q.append(v)
        if parent[t] is None:
            break
        bottleneck = math.inf
        cur = t
        path_nodes = [g.nodes[t]]
        while cur != s:
            prev, pos = parent[cur]  # type: ignore[misc]
            bottleneck = min(bottleneck, g.adj[prev][pos][2])
            cur = prev
            path_nodes.append(g.nodes[cur])
        path_nodes.reverse()
        cur = t
        while cur != s:
            prev, pos = parent[cur]  # type: ignore[misc]
            edge = g.adj[prev][pos]
            edge[2] -= bottleneck
            g.adj[cur][edge[1]][2] += bottleneck
            cur = prev
        total += bottleneck
        paths.append({"path": path_nodes, "flow": round(bottleneck, 9)})
    return total, paths


def _dinic(g: _ResidualGraph, s: int, t: int) -> float:
    total = 0.0
    while True:
        level = [-1] * g.n
        level[s] = 0
        q: deque[int] = deque([s])
        while q:
            u = q.popleft()
            for v, _, cap, _, _, _ in g.adj[u]:
                if cap > EPS and level[v] == -1:
                    level[v] = level[u] + 1
                    q.append(v)
        if level[t] == -1:
            break
        it = [0] * g.n

        def _dfs(u: int, pushed: float) -> float:
            if u == t or pushed <= EPS:
                return pushed
            while it[u] < len(g.adj[u]):
                pos = it[u]
                v, rev, cap, _, _, _ = g.adj[u][pos]
                if cap > EPS and level[v] == level[u] + 1:
                    tr = _dfs(v, min(pushed, cap))
                    if tr > EPS:
                        g.adj[u][pos][2] -= tr
                        g.adj[v][rev][2] += tr
                        return tr
                it[u] += 1
            return 0.0

        while True:
            pushed = _dfs(s, math.inf)
            if pushed <= EPS:
                break
            total += pushed
    return total


def _tool_max_flow(args: dict[str, Any]) -> dict[str, Any]:
    source = str(args.get("source", ""))
    sink = str(args.get("sink", ""))
    if not source or not sink or source == sink:
        raise ValueError("source and sink must be distinct non-empty strings")
    algo = str(args.get("algorithm", "edmonds_karp"))
    if algo not in {"edmonds_karp", "dinic"}:
        raise ValueError("algorithm must be 'edmonds_karp' or 'dinic'")
    edges = _parse_edges(args.get("edges"))
    nodes = _collect_nodes(edges, [source, sink])
    g = _ResidualGraph(nodes, edges)
    s_idx, t_idx = g.idx[source], g.idx[sink]
    if algo == "edmonds_karp":
        max_f, paths = _edmonds_karp(g, s_idx, t_idx)
    else:
        max_f = _dinic(g, s_idx, t_idx)
        paths = []
    return {
        "algorithm": algo,
        "source": source,
        "sink": sink,
        "max_flow": round(max_f, 9),
        "augmenting_path_count": len(paths),
        "augmenting_paths": paths,
        "edge_flows": g.edge_flows(),
    }


def _tool_min_cut(args: dict[str, Any]) -> dict[str, Any]:
    source = str(args.get("source", ""))
    sink = str(args.get("sink", ""))
    if not source or not sink or source == sink:
        raise ValueError("source and sink must be distinct non-empty strings")
    edges = _parse_edges(args.get("edges"))
    nodes = _collect_nodes(edges, [source, sink])
    g = _ResidualGraph(nodes, edges)
    s_idx, t_idx = g.idx[source], g.idx[sink]
    max_f = _dinic(g, s_idx, t_idx)
    reachable = g.reachable_from(s_idx)
    s_side = [nodes[i] for i in sorted(reachable)]
    t_side = [nodes[i] for i in range(len(nodes)) if i not in reachable]
    cut_edges = [
        {"from": e["u"], "to": e["v"], "capacity": round(e["cap"], 9)}
        for e in edges
        if g.idx[e["u"]] in reachable and g.idx[e["v"]] not in reachable
    ]
    cut_value = sum(e["capacity"] for e in cut_edges)
    return {
        "source": source,
        "sink": sink,
        "max_flow": round(max_f, 9),
        "cut_value": round(cut_value, 9),
        "s_side": s_side,
        "t_side": t_side,
        "cut_edges": cut_edges,
    }


def _tool_min_cost_flow(args: dict[str, Any]) -> dict[str, Any]:
    source = str(args.get("source", ""))
    sink = str(args.get("sink", ""))
    if not source or not sink or source == sink:
        raise ValueError("source and sink must be distinct non-empty strings")
    edges = _parse_edges(args.get("edges"), need_cost=True)
    target = args.get("target_flow")
    flow_limit = _parse_num(target, "target_flow", allow_neg=False) if target is not None else math.inf
    nodes = _collect_nodes(edges, [source, sink])
    g = _ResidualGraph(nodes, edges)
    s, t = g.idx[source], g.idx[sink]

    total_flow = 0.0
    total_cost = 0.0
    while total_flow < flow_limit - EPS:
        dist = [math.inf] * g.n
        in_queue = [False] * g.n
        parent: list[tuple[int, int] | None] = [None] * g.n
        dist[s] = 0.0
        q: deque[int] = deque([s])
        in_queue[s] = True
        relax_count = [0] * g.n
        while q:
            u = q.popleft()
            in_queue[u] = False
            for pos, (v, _, cap, cost, _, _) in enumerate(g.adj[u]):
                if cap > EPS and dist[u] + cost < dist[v] - EPS:
                    dist[v] = dist[u] + cost
                    parent[v] = (u, pos)
                    if not in_queue[v]:
                        q.append(v)
                        in_queue[v] = True
                        relax_count[v] += 1
                        if relax_count[v] > g.n:
                            raise ValueError("negative-cost cycle detected")
        if parent[t] is None:
            break
        push = flow_limit - total_flow
        cur = t
        while cur != s:
            prev, pos = parent[cur]  # type: ignore[misc]
            push = min(push, g.adj[prev][pos][2])
            cur = prev
        cur = t
        while cur != s:
            prev, pos = parent[cur]  # type: ignore[misc]
            edge = g.adj[prev][pos]
            edge[2] -= push
            g.adj[cur][edge[1]][2] += push
            cur = prev
        total_flow += push
        total_cost += push * dist[t]

    return {
        "source": source,
        "sink": sink,
        "total_flow": round(total_flow, 9),
        "total_cost": round(total_cost, 9),
        "target_met": True if target is None else abs(total_flow - flow_limit) <= 1e-6,
        "edge_flows": [ef for ef in g.edge_flows() if ef["flow"] > EPS],
    }


def _tool_multi_source(args: dict[str, Any]) -> dict[str, Any]:
    raw_sources = args.get("sources")
    raw_sinks = args.get("sinks")
    if not isinstance(raw_sources, list) or not raw_sources:
        raise ValueError("sources must be a non-empty list")
    if not isinstance(raw_sinks, list) or not raw_sinks:
        raise ValueError("sinks must be a non-empty list")
    base_edges = _parse_edges(args.get("edges"))
    big_cap = max(1.0, sum(e["cap"] for e in base_edges) + 1.0)
    super_s = "__super_source__"
    super_t = "__super_sink__"
    aug_edges = list(base_edges)

    src_names: list[str] = []
    for item in raw_sources:
        if isinstance(item, dict):
            node = str(item["node"])
            cap = _parse_num(item.get("supply", big_cap), "supply")
        else:
            node = str(item)
            cap = big_cap
        src_names.append(node)
        aug_edges.append({"u": super_s, "v": node, "cap": cap, "cost": 0.0})

    snk_names: list[str] = []
    for item in raw_sinks:
        if isinstance(item, dict):
            node = str(item["node"])
            cap = _parse_num(item.get("demand", big_cap), "demand")
        else:
            node = str(item)
            cap = big_cap
        snk_names.append(node)
        aug_edges.append({"u": node, "v": super_t, "cap": cap, "cost": 0.0})

    nodes = _collect_nodes(aug_edges, [super_s, super_t])
    g = _ResidualGraph(nodes, aug_edges)
    max_f = _dinic(g, g.idx[super_s], g.idx[super_t])
    real_flows = [
        ef for ef in g.edge_flows() if ef["from"] != super_s and ef["to"] != super_t
    ]
    return {
        "sources": src_names,
        "sinks": snk_names,
        "max_flow": round(max_f, 9),
        "edge_flows": real_flows,
    }


_DISPATCH = {
    "max_flow": _tool_max_flow,
    "min_cut": _tool_min_cut,
    "min_cost_flow": _tool_min_cost_flow,
    "multi_source_flow": _tool_multi_source,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError, KeyError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="graph_flow_max")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
