"""Pure-stdlib layered proximity-graph ANN index (HNSW/NSW-lite)."""

from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-hnsw-lite-index"

_VALID_METRICS = frozenset({"cosine", "l2"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_index",
        "description": "Build a deterministic layered proximity-graph index and return structural stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array", "items": {"type": "object"}},
                "metric": {"type": "string", "enum": ["cosine", "l2"]},
                "m": {"type": "integer"},
                "ef_construction": {"type": "integer"},
            },
            "required": ["vectors"],
        },
    },
    {
        "name": "ann_search",
        "description": "Run HNSW-lite approximate nearest-neighbor search with cosine or L2 distance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array", "items": {"type": "object"}},
                "query": {"type": "array", "items": {"type": "number"}},
                "top_k": {"type": "integer"},
                "metric": {"type": "string", "enum": ["cosine", "l2"]},
                "m": {"type": "integer"},
                "ef_construction": {"type": "integer"},
                "ef_search": {"type": "integer"},
            },
            "required": ["vectors", "query"],
        },
    },
    {
        "name": "benchmark_recall",
        "description": "Benchmark HNSW-lite Recall@K and distance-evaluation savings against exact scan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array"},
                "k": {"type": "integer"},
                "metric": {"type": "string", "enum": ["cosine", "l2"]},
                "m": {"type": "integer"},
                "ef_construction": {"type": "integer"},
                "ef_search": {"type": "integer"},
            },
            "required": ["vectors", "queries"],
        },
    },
    {
        "name": "tune_params",
        "description": "Sweep candidate (m, ef_search) settings to hit a target Recall@K with minimum evals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array"},
                "k": {"type": "integer"},
                "m_values": {"type": "array", "items": {"type": "integer"}},
                "ef_values": {"type": "array", "items": {"type": "integer"}},
                "target_recall": {"type": "number"},
                "metric": {"type": "string", "enum": ["cosine", "l2"]},
            },
            "required": ["vectors", "queries"],
        },
    },
    {
        "name": "inspect_layers",
        "description": "Inspect node counts, average degree, and entry-point info across graph layers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array", "items": {"type": "object"}},
                "metric": {"type": "string", "enum": ["cosine", "l2"]},
                "m": {"type": "integer"},
                "ef_construction": {"type": "integer"},
            },
            "required": ["vectors"],
        },
    },
]


def _parse_vec(raw: Any, label: str) -> list[float]:
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{label} must be a non-empty numeric list")
    out = []
    for v in raw:
        fv = float(v)
        if not math.isfinite(fv):
            raise ValueError(f"{label} contains non-finite value: {v!r}")
        out.append(fv)
    return out


def _normalize_corpus(vectors: list[dict[str, Any]]) -> tuple[list[tuple[str, list[float]]], int]:
    if not isinstance(vectors, list) or not vectors:
        raise ValueError("vectors must be a non-empty list")
    out: list[tuple[str, list[float]]] = []
    seen: set[str] = set()
    dim: int | None = None
    for idx, raw in enumerate(vectors):
        if not isinstance(raw, dict):
            raise ValueError(f"Vector at index {idx} must be an object")
        vid = str(raw.get("id", f"v-{idx + 1}")).strip()
        if not vid or vid in seen:
            raise ValueError(f"Invalid or duplicate vector id: {vid!r}")
        seen.add(vid)
        vals = _parse_vec(raw.get("values", raw.get("vector")), f"vector {vid}")
        if dim is None:
            dim = len(vals)
        elif len(vals) != dim:
            raise ValueError(f"Dimension mismatch for {vid}: expected {dim}, got {len(vals)}")
        out.append((vid, vals))
    assert dim is not None
    return out, dim


def _distance(a: list[float], b: list[float], metric: str) -> float:
    if metric == "l2":
        return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 1.0
    cos = sum(x * y for x, y in zip(a, b)) / (na * nb)
    return max(0.0, 1.0 - cos)


def _assign_level(vid: str, m: int) -> int:
    """Deterministically assign a node's max layer via geometric distribution."""
    digest = hashlib.sha256(f"lvl:{vid}".encode("utf-8")).digest()
    u = max(1e-9, int.from_bytes(digest[:8], "big") / float(1 << 64))
    ml = 1.0 / math.log(max(2, m))
    return min(6, int(-math.log(u) * ml))


def _search_layer(
    query: list[float],
    entry_ids: list[str],
    layer_adj: dict[str, list[str]],
    vec_map: dict[str, list[float]],
    metric: str,
    ef: int,
) -> tuple[list[tuple[float, str]], int]:
    """Beam search on a single graph layer returning sorted (distance, id) pairs and eval count."""
    evals = 0
    visited: set[str] = set()
    candidates: list[tuple[float, str]] = []
    results: list[tuple[float, str]] = []
    for eid in entry_ids:
        if eid not in visited and eid in vec_map:
            visited.add(eid)
            d = _distance(query, vec_map[eid], metric)
            evals += 1
            heapq.heappush(candidates, (d, eid))
            heapq.heappush(results, (-d, eid))

    while candidates:
        c_dist, cur = heapq.heappop(candidates)
        worst = -results[0][0] if results else float("inf")
        if c_dist > worst and len(results) >= ef:
            break
        for nbr in layer_adj.get(cur, ()):
            if nbr in visited:
                continue
            visited.add(nbr)
            d = _distance(query, vec_map[nbr], metric)
            evals += 1
            worst = -results[0][0] if results else float("inf")
            if d < worst or len(results) < ef:
                heapq.heappush(candidates, (d, nbr))
                heapq.heappush(results, (-d, nbr))
                if len(results) > ef:
                    heapq.heappop(results)

    ordered = sorted((-d, nid) for d, nid in results)
    return ordered, evals


def _construct_graph(
    items: list[tuple[str, list[float]]],
    metric: str,
    m: int = 8,
    ef_construction: int = 24,
) -> dict[str, Any]:
    """Build a deterministic HNSW-lite layered proximity graph."""
    if metric not in _VALID_METRICS:
        raise ValueError(f"metric must be one of {sorted(_VALID_METRICS)}")
    if m < 2 or m > 64:
        raise ValueError("m must be between 2 and 64")
    if ef_construction < 2:
        raise ValueError("ef_construction must be >= 2")

    vec_map = {vid: vec for vid, vec in items}
    levels = {vid: _assign_level(vid, m) for vid, _ in items}
    max_lvl = max(levels.values())
    layers: dict[int, dict[str, list[str]]] = {lvl: {} for lvl in range(max_lvl + 1)}

    entry_point: str | None = None
    entry_level = -1

    for vid, vec in items:
        node_lvl = levels[vid]
        for lvl in range(node_lvl + 1):
            layers[lvl].setdefault(vid, [])
        if entry_point is None:
            entry_point = vid
            entry_level = node_lvl
            continue

        cur_ep = [entry_point]
        for lvl in range(entry_level, node_lvl, -1):
            found, _ = _search_layer(vec, cur_ep, layers[lvl], vec_map, metric, ef=1)
            if found:
                cur_ep = [found[0][1]]

        for lvl in range(min(entry_level, node_lvl), -1, -1):
            max_deg = m * 2 if lvl == 0 else m
            found, _ = _search_layer(vec, cur_ep, layers[lvl], vec_map, metric, ef=ef_construction)
            neighbors = [nid for _, nid in found[:max_deg] if nid != vid]
            layers[lvl][vid] = neighbors
            for nid in neighbors:
                nbr_list = layers[lvl].setdefault(nid, [])
                if vid not in nbr_list:
                    nbr_list.append(vid)
                    if len(nbr_list) > max_deg:
                        nbr_list.sort(key=lambda x: (_distance(vec_map[nid], vec_map[x], metric), x))
                        del nbr_list[max_deg:]
            if neighbors:
                cur_ep = neighbors[: max(1, min(4, len(neighbors)))]

        if node_lvl > entry_level:
            entry_point = vid
            entry_level = node_lvl

    return {
        "metric": metric,
        "m": m,
        "ef_construction": ef_construction,
        "max_level": entry_level,
        "entry_point": entry_point,
        "vec_map": vec_map,
        "layers": layers,
        "node_count": len(items),
    }


def _query_graph(graph: dict[str, Any], query: list[float], top_k: int, ef_search: int) -> tuple[list[tuple[float, str]], int]:
    """Query a constructed HNSW-lite graph."""
    ep = graph["entry_point"]
    if ep is None:
        return [], 0
    cur_ep = [ep]
    total_evals = 0
    for lvl in range(graph["max_level"], 0, -1):
        found, ev = _search_layer(query, cur_ep, graph["layers"][lvl], graph["vec_map"], graph["metric"], ef=1)
        total_evals += ev
        if found:
            cur_ep = [found[0][1]]
    ef = max(top_k, ef_search)
    found, ev = _search_layer(query, cur_ep, graph["layers"][0], graph["vec_map"], graph["metric"], ef=ef)
    total_evals += ev
    return found[:top_k], total_evals


def _layer_summary(graph: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for lvl in range(graph["max_level"] + 1):
        adj = graph["layers"][lvl]
        n = len(adj)
        edge_sum = sum(len(v) for v in adj.values())
        rows.append({
            "level": lvl,
            "node_count": n,
            "directed_edges": edge_sum,
            "avg_degree": round((edge_sum / n) if n else 0.0, 2),
        })
    return rows


def build_index(
    vectors: list[dict[str, Any]],
    metric: str = "cosine",
    m: int = 8,
    ef_construction: int = 24,
) -> dict[str, Any]:
    """Build an HNSW-lite graph index and return structural statistics."""
    items, dim = _normalize_corpus(vectors)
    graph = _construct_graph(items, metric=metric, m=m, ef_construction=ef_construction)
    return {
        "metric": metric,
        "dimension": dim,
        "node_count": graph["node_count"],
        "m": m,
        "ef_construction": ef_construction,
        "max_level": graph["max_level"],
        "entry_point": graph["entry_point"],
        "layers": _layer_summary(graph),
    }


def ann_search(
    vectors: list[dict[str, Any]],
    query: list[float],
    top_k: int = 5,
    metric: str = "cosine",
    m: int = 8,
    ef_construction: int = 24,
    ef_search: int = 16,
) -> dict[str, Any]:
    """Search float vectors using HNSW-lite approximate nearest neighbors."""
    if top_k < 1 or ef_search < 1:
        raise ValueError("top_k and ef_search must be positive")
    items, dim = _normalize_corpus(vectors)
    q = _parse_vec(query, "query")
    if len(q) != dim:
        raise ValueError(f"Query dimension mismatch: expected {dim}, got {len(q)}")
    graph = _construct_graph(items, metric=metric, m=m, ef_construction=ef_construction)
    hits, evals = _query_graph(graph, q, top_k=min(top_k, len(items)), ef_search=ef_search)
    return {
        "metric": metric,
        "top_k": top_k,
        "ef_search": ef_search,
        "distance_evals": evals,
        "corpus_size": len(items),
        "results": [
            {"rank": i, "id": vid, "distance": round(d, 6)}
            for i, (d, vid) in enumerate(hits, start=1)
        ],
    }


def benchmark_recall(
    vectors: list[dict[str, Any]],
    queries: list[Any],
    k: int = 3,
    metric: str = "cosine",
    m: int = 8,
    ef_construction: int = 24,
    ef_search: int = 16,
) -> dict[str, Any]:
    """Benchmark HNSW-lite Recall@K and eval savings vs exact brute-force scan."""
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    items, dim = _normalize_corpus(vectors)
    eff_k = max(1, min(int(k), len(items)))
    graph = _construct_graph(items, metric=metric, m=m, ef_construction=ef_construction)
    recalls: list[float] = []
    evals_list: list[int] = []
    for idx, q_raw in enumerate(queries):
        qv = q_raw.get("values") if isinstance(q_raw, dict) else q_raw
        q = _parse_vec(qv, f"query {idx}")
        if len(q) != dim:
            raise ValueError(f"Query {idx} dimension mismatch: expected {dim}, got {len(q)}")
        exact = sorted(((_distance(q, v, metric), vid) for vid, v in items), key=lambda t: (t[0], t[1]))[:eff_k]
        exact_ids = {vid for _, vid in exact}
        hits, ev = _query_graph(graph, q, top_k=eff_k, ef_search=ef_search)
        ann_ids = {vid for _, vid in hits}
        recalls.append(len(exact_ids.intersection(ann_ids)) / eff_k)
        evals_list.append(ev)

    avg_evals = sum(evals_list) / len(evals_list)
    return {
        "k": eff_k,
        "metric": metric,
        "m": m,
        "ef_search": ef_search,
        "corpus_size": len(items),
        "query_count": len(queries),
        "recall_at_k": round(sum(recalls) / len(recalls), 4),
        "avg_distance_evals": round(avg_evals, 2),
        "exact_distance_evals": len(items),
        "eval_ratio": round(avg_evals / len(items), 4),
    }


def tune_params(
    vectors: list[dict[str, Any]],
    queries: list[Any],
    k: int = 3,
    m_values: list[int] | None = None,
    ef_values: list[int] | None = None,
    target_recall: float = 0.9,
    metric: str = "cosine",
) -> dict[str, Any]:
    """Sweep candidate (m, ef_search) settings against target_recall."""
    ms = sorted({int(x) for x in (m_values or [4, 8]) if int(x) >= 2})
    efs = sorted({int(x) for x in (ef_values or [4, 8, 16]) if int(x) >= 1})
    if not ms or not efs:
        raise ValueError("Provide valid m_values (>=2) and ef_values (>=1)")
    trials = []
    for m in ms:
        for ef in efs:
            res = benchmark_recall(vectors, queries, k=k, metric=metric, m=m, ef_construction=max(16, ef), ef_search=ef)
            trials.append({
                "m": m,
                "ef_search": ef,
                "recall_at_k": res["recall_at_k"],
                "avg_distance_evals": res["avg_distance_evals"],
                "meets_target": res["recall_at_k"] >= target_recall,
            })
    passing = [t for t in trials if t["meets_target"]]
    if passing:
        best = min(passing, key=lambda t: (t["avg_distance_evals"], t["m"], t["ef_search"]))
    else:
        best = max(trials, key=lambda t: (t["recall_at_k"], -t["avg_distance_evals"]))
    return {"target_recall": target_recall, "best": best, "trials": trials}


def inspect_layers(
    vectors: list[dict[str, Any]],
    metric: str = "cosine",
    m: int = 8,
    ef_construction: int = 24,
) -> dict[str, Any]:
    """Return layer breakdown and entry point info."""
    return build_index(vectors, metric=metric, m=m, ef_construction=ef_construction)


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_index":
            result = build_index(
                args["vectors"],
                metric=str(args.get("metric", "cosine")),
                m=int(args.get("m", 8)),
                ef_construction=int(args.get("ef_construction", 24)),
            )
        elif tool_name == "ann_search":
            result = ann_search(
                args["vectors"],
                args["query"],
                top_k=int(args.get("top_k", 5)),
                metric=str(args.get("metric", "cosine")),
                m=int(args.get("m", 8)),
                ef_construction=int(args.get("ef_construction", 24)),
                ef_search=int(args.get("ef_search", 16)),
            )
        elif tool_name == "benchmark_recall":
            result = benchmark_recall(
                args["vectors"],
                args["queries"],
                k=int(args.get("k", 3)),
                metric=str(args.get("metric", "cosine")),
                m=int(args.get("m", 8)),
                ef_construction=int(args.get("ef_construction", 24)),
                ef_search=int(args.get("ef_search", 16)),
            )
        elif tool_name == "tune_params":
            result = tune_params(
                args["vectors"],
                args["queries"],
                k=int(args.get("k", 3)),
                m_values=args.get("m_values"),
                ef_values=args.get("ef_values"),
                target_recall=float(args.get("target_recall", 0.9)),
                metric=str(args.get("metric", "cosine")),
            )
        elif tool_name == "inspect_layers":
            result = inspect_layers(
                args["vectors"],
                metric=str(args.get("metric", "cosine")),
                m=int(args.get("m", 8)),
                ef_construction=int(args.get("ef_construction", 24)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="HNSW-lite approximate nearest-neighbor index")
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
