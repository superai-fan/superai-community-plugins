"""Pure-stdlib knowledge-graph missing-edge link prediction toolkit."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-kg-link-predict"

_VALID_METRICS = (
    "common_neighbors",
    "adamic_adar",
    "jaccard",
    "preferential_attachment",
    "resource_allocation",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "predict_links",
        "description": "Rank top-K candidate missing edges using common_neighbors, adamic_adar, jaccard, preferential_attachment, or resource_allocation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "metric": {"type": "string", "enum": list(_VALID_METRICS)},
                "top_k": {"type": "integer"},
                "min_score": {"type": "number"},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "recommend_for_node",
        "description": "Recommend top-K missing linked entities for a specific target node.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "node": {"type": "string"},
                "metric": {"type": "string", "enum": list(_VALID_METRICS)},
                "top_k": {"type": "integer"},
            },
            "required": ["edges", "node"],
        },
    },
    {
        "name": "explain_pair",
        "description": "Compute all five link-prediction scores and shared-neighbor weights for one (u, v) pair.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "items": {"type": "object"}},
                "u": {"type": "string"},
                "v": {"type": "string"},
            },
            "required": ["edges", "u", "v"],
        },
    },
    {
        "name": "compare_metrics",
        "description": "Compare top-K predicted edge sets produced by all five heuristics.",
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
        "name": "evaluate_holdout",
        "description": "Evaluate AUC-lite and Hits@K of a metric on held-out positive edges vs negative pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "train_edges": {"type": "array", "items": {"type": "object"}},
                "holdout_edges": {"type": "array", "items": {"type": "object"}},
                "metric": {"type": "string", "enum": list(_VALID_METRICS)},
                "k": {"type": "integer"},
            },
            "required": ["train_edges", "holdout_edges"],
        },
    },
]


def _build_adj(edges: list[dict[str, Any]]) -> tuple[dict[str, set[str]], list[str]]:
    if not isinstance(edges, list):
        raise ValueError("edges must be a list")
    adj: dict[str, set[str]] = defaultdict(set)
    nodes: set[str] = set()
    for idx, raw in enumerate(edges):
        if isinstance(raw, (list, tuple)) and len(raw) >= 2:
            u, v = str(raw[0]).strip(), str(raw[1]).strip()
        elif isinstance(raw, dict):
            u = str(raw.get("src", raw.get("source", ""))).strip()
            v = str(raw.get("dst", raw.get("target", ""))).strip()
        else:
            raise ValueError(f"Edge {idx} must be an object or 2-element array")
        if not u or not v:
            raise ValueError(f"Edge {idx} requires non-empty endpoints")
        nodes.add(u)
        nodes.add(v)
        if u != v:
            adj[u].add(v)
            adj[v].add(u)
    return {n: adj.get(n, set()) for n in sorted(nodes)}, sorted(nodes)


def _pair_scores(adj: dict[str, set[str]], u: str, v: str) -> dict[str, Any]:
    nu = adj.get(u, set())
    nv = adj.get(v, set())
    common = sorted(nu.intersection(nv))
    union_len = len(nu.union(nv))
    cn = float(len(common))
    jac = (cn / union_len) if union_len > 0 else 0.0
    pa = float(len(nu) * len(nv))
    aa = 0.0
    ra = 0.0
    contribs = []
    for z in common:
        deg_z = len(adj.get(z, set()))
        aa_w = (1.0 / math.log(deg_z)) if deg_z > 1 else 0.0
        ra_w = (1.0 / deg_z) if deg_z > 0 else 0.0
        aa += aa_w
        ra += ra_w
        contribs.append({"node": z, "degree": deg_z, "aa_weight": round(aa_w, 4), "ra_weight": round(ra_w, 4)})
    contribs.sort(key=lambda r: (-r["aa_weight"], r["node"]))
    return {
        "common_neighbors": cn,
        "adamic_adar": round(aa, 5),
        "jaccard": round(jac, 5),
        "preferential_attachment": pa,
        "resource_allocation": round(ra, 5),
        "shared_nodes": common,
        "contributions": contribs,
    }


def predict_links(
    edges: list[dict[str, Any]],
    metric: str = "adamic_adar",
    top_k: int = 10,
    min_score: float = 0.0,
) -> dict[str, Any]:
    """Rank candidate missing edges by selected link-prediction heuristic."""
    if metric not in _VALID_METRICS:
        raise ValueError(f"metric must be one of {list(_VALID_METRICS)}")
    if top_k < 1:
        raise ValueError("top_k must be positive")
    adj, nodes = _build_adj(edges)
    preds = []
    for i in range(len(nodes)):
        u = nodes[i]
        for j in range(i + 1, len(nodes)):
            v = nodes[j]
            if v in adj[u]:
                continue
            sc = _pair_scores(adj, u, v)
            val = float(sc[metric])
            if val > min_score:
                preds.append({
                    "pair": [u, v],
                    "score": round(val, 5),
                    "common_count": len(sc["shared_nodes"]),
                    "shared_nodes": sc["shared_nodes"][:10],
                })
    preds.sort(key=lambda r: (-r["score"], r["pair"]))
    return {
        "metric": metric,
        "node_count": len(nodes),
        "candidate_count": len(preds),
        "predictions": preds[:top_k],
    }


def recommend_for_node(
    edges: list[dict[str, Any]],
    node: str,
    metric: str = "adamic_adar",
    top_k: int = 5,
) -> dict[str, Any]:
    """Recommend missing neighbor links for a single entity node."""
    if metric not in _VALID_METRICS:
        raise ValueError(f"metric must be one of {list(_VALID_METRICS)}")
    adj, nodes = _build_adj(edges)
    target = str(node).strip()
    if target not in adj:
        raise ValueError(f"Node not found in graph: {target}")
    recs = []
    for other in nodes:
        if other == target or other in adj[target]:
            continue
        sc = _pair_scores(adj, target, other)
        val = float(sc[metric])
        if val > 0.0:
            recs.append({
                "node": other,
                "score": round(val, 5),
                "shared_nodes": sc["shared_nodes"][:10],
            })
    recs.sort(key=lambda r: (-r["score"], r["node"]))
    return {
        "target_node": target,
        "metric": metric,
        "existing_degree": len(adj[target]),
        "recommendations": recs[: max(1, int(top_k))],
    }


def explain_pair(edges: list[dict[str, Any]], u: str, v: str) -> dict[str, Any]:
    """Compute all five heuristic scores and shared-node contributions for one pair."""
    adj, _ = _build_adj(edges)
    su, sv = str(u).strip(), str(v).strip()
    if not su or not sv:
        raise ValueError("u and v must be non-empty node IDs")
    sc = _pair_scores(adj, su, sv)
    return {
        "pair": [su, sv],
        "already_connected": sv in adj.get(su, set()),
        "scores": {m: sc[m] for m in _VALID_METRICS},
        "shared_nodes": sc["shared_nodes"],
        "contributions": sc["contributions"],
    }


def compare_metrics(edges: list[dict[str, Any]], top_k: int = 5) -> dict[str, Any]:
    """Compare top-K predicted edges across all five heuristics."""
    results: dict[str, list[list[str]]] = {}
    for m in _VALID_METRICS:
        out = predict_links(edges, metric=m, top_k=top_k)
        results[m] = [p["pair"] for p in out["predictions"]]
    sets = {m: {tuple(p) for p in pairs} for m, pairs in results.items()}
    consensus = sorted(set.intersection(*sets.values())) if sets else []
    return {
        "top_k": top_k,
        "by_metric": results,
        "consensus_pairs": [list(p) for p in consensus],
        "consensus_count": len(consensus),
    }


def evaluate_holdout(
    train_edges: list[dict[str, Any]],
    holdout_edges: list[dict[str, Any]],
    metric: str = "adamic_adar",
    k: int = 5,
) -> dict[str, Any]:
    """Evaluate AUC-lite and Hits@K against held-out positive edges."""
    if metric not in _VALID_METRICS:
        raise ValueError(f"metric must be one of {list(_VALID_METRICS)}")
    adj, nodes = _build_adj(train_edges)
    pos_pairs = set()
    for raw in holdout_edges:
        u = str(raw["src"] if isinstance(raw, dict) else raw[0]).strip()
        v = str(raw["dst"] if isinstance(raw, dict) else raw[1]).strip()
        if u != v and v not in adj.get(u, set()):
            pos_pairs.add((u, v) if u < v else (v, u))
    if not pos_pairs:
        raise ValueError("holdout_edges contains no valid unseen edges")

    neg_scores = []
    pos_scores = []
    all_ranked = []
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            u, v = nodes[i], nodes[j]
            if v in adj[u]:
                continue
            val = float(_pair_scores(adj, u, v)[metric])
            pair = (u, v)
            all_ranked.append((val, pair))
            if pair in pos_pairs:
                pos_scores.append(val)
            else:
                neg_scores.append(val)

    all_ranked.sort(key=lambda t: (-t[0], t[1]))
    top_k_pairs = {p for _, p in all_ranked[: max(1, int(k))]}
    hits_at_k = len(pos_pairs.intersection(top_k_pairs)) / len(pos_pairs)

    if pos_scores and neg_scores:
        wins = 0.0
        for ps in pos_scores:
            for ns in neg_scores:
                if ps > ns:
                    wins += 1.0
                elif ps == ns:
                    wins += 0.5
        auc = wins / (len(pos_scores) * len(neg_scores))
    else:
        auc = 0.5

    return {
        "metric": metric,
        "holdout_count": len(pos_pairs),
        "negative_count": len(neg_scores),
        "auc_lite": round(auc, 4),
        "hits_at_k": round(hits_at_k, 4),
        "k": int(k),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "predict_links":
            result = predict_links(
                args["edges"],
                metric=str(args.get("metric", "adamic_adar")),
                top_k=int(args.get("top_k", 10)),
                min_score=float(args.get("min_score", 0.0)),
            )
        elif tool_name == "recommend_for_node":
            result = recommend_for_node(
                args["edges"],
                args["node"],
                metric=str(args.get("metric", "adamic_adar")),
                top_k=int(args.get("top_k", 5)),
            )
        elif tool_name == "explain_pair":
            result = explain_pair(args["edges"], args["u"], args["v"])
        elif tool_name == "compare_metrics":
            result = compare_metrics(args["edges"], top_k=int(args.get("top_k", 5)))
        elif tool_name == "evaluate_holdout":
            result = evaluate_holdout(
                args["train_edges"],
                args["holdout_edges"],
                metric=str(args.get("metric", "adamic_adar")),
                k=int(args.get("k", 5)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Knowledge-graph link prediction toolkit")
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
