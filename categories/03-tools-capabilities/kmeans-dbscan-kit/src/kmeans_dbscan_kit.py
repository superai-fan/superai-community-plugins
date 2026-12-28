"""Pure-Python k-means++, DBSCAN, Silhouette, Davies-Bouldin, and elbow sweep."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter, deque
from typing import Any, Sequence

PLUGIN_ID = "superai-kmeans-dbscan-kit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "kmeans_fit",
        "description": "Cluster N-D points via seeded k-means++ and compute Silhouette/DB metrics.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "k": {"type": "integer", "minimum": 1},
                "max_iter": {"type": "integer", "default": 100},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["points", "k"],
        },
    },
    {
        "name": "dbscan_fit",
        "description": "Run density-based DBSCAN clustering with core/border/noise detection.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "eps": {"type": "number"},
                "min_samples": {"type": "integer", "default": 3},
            },
            "required": ["points", "eps"],
        },
    },
    {
        "name": "evaluate_clustering",
        "description": "Compute Silhouette score and Davies-Bouldin index for labeled points.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "labels": {"type": "array"},
            },
            "required": ["points", "labels"],
        },
    },
    {
        "name": "elbow_sweep",
        "description": "Sweep k values for k-means++ returning WCSS inertia and Silhouette scores.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "k_min": {"type": "integer", "default": 2},
                "k_max": {"type": "integer", "default": 6},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["points"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_points(raw: Any) -> list[list[float]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("points must be a non-empty 2D list of coordinates")
    if not all(isinstance(p, list) for p in raw):
        raise ValueError("each point must be a list of coordinates")
    dim = len(raw[0])
    if dim == 0 or any(len(p) != dim for p in raw):
        raise ValueError("all points must share equal positive dimension")
    pts: list[list[float]] = []
    for i, p in enumerate(raw):
        vec = [float(x) for x in p]
        if any(not math.isfinite(v) for v in vec):
            raise ValueError(f"points[{i}] contains non-finite value")
        pts.append(vec)
    return pts


def _dist_sq(a: Sequence[float], b: Sequence[float]) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b))


def _dist(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(_dist_sq(a, b))


def _mean_vec(pts: Sequence[Sequence[float]]) -> list[float]:
    d = len(pts[0])
    n = len(pts)
    return [sum(p[j] for p in pts) / n for j in range(d)]


def _kmeans_plus_plus_init(pts: list[list[float]], k: int, rng: random.Random) -> list[list[float]]:
    centers = [pts[rng.randrange(len(pts))][:]]
    while len(centers) < k:
        dists = [min(_dist_sq(p, c) for c in centers) for p in pts]
        total = sum(dists)
        if total <= 1e-18:
            centers.append(pts[rng.randrange(len(pts))][:])
            continue
        r = rng.random() * total
        acc = 0.0
        picked = pts[-1]
        for p, d_sq in zip(pts, dists):
            acc += d_sq
            if acc >= r:
                picked = p
                break
        centers.append(picked[:])
    return centers


def _run_kmeans(pts: list[list[float]], k: int, max_iter: int, seed: int) -> tuple[list[int], list[list[float]], float, int]:
    n = len(pts)
    if k < 1 or k > n:
        raise ValueError(f"k must be between 1 and {n}")
    rng = random.Random(seed)
    centers = _kmeans_plus_plus_init(pts, k, rng)
    labels = [-1] * n
    iters = 0
    for it in range(1, max_iter + 1):
        iters = it
        changed = False
        for i, p in enumerate(pts):
            best_c = min(range(k), key=lambda c: _dist_sq(p, centers[c]))
            if labels[i] != best_c:
                labels[i] = best_c
                changed = True
        new_centers: list[list[float]] = []
        for c in range(k):
            members = [pts[i] for i in range(n) if labels[i] == c]
            if members:
                new_centers.append(_mean_vec(members))
            else:
                new_centers.append(pts[rng.randrange(n)][:])
        centers = new_centers
        if not changed:
            break
    wcss = sum(_dist_sq(pts[i], centers[labels[i]]) for i in range(n))
    return labels, centers, wcss, iters


def _quality_metrics(pts: Sequence[Sequence[float]], labels: Sequence[int]) -> tuple[float | None, float | None]:
    groups: dict[int, list[int]] = {}
    for i, lbl in enumerate(labels):
        if lbl >= 0:
            groups.setdefault(lbl, []).append(i)
    c_ids = sorted(groups.keys())
    if len(c_ids) < 2:
        return None, None

    # Silhouette score over non-noise points
    sil_vals: list[float] = []
    for c in c_ids:
        members = groups[c]
        for i in members:
            if len(members) == 1:
                sil_vals.append(0.0)
                continue
            a_i = sum(_dist(pts[i], pts[j]) for j in members if j != i) / (len(members) - 1)
            b_i = min(
                sum(_dist(pts[i], pts[j]) for j in groups[other]) / len(groups[other])
                for other in c_ids
                if other != c
            )
            denom = max(a_i, b_i)
            sil_vals.append((b_i - a_i) / denom if denom > 1e-12 else 0.0)
    silhouette = sum(sil_vals) / len(sil_vals) if sil_vals else None

    # Davies-Bouldin index
    centroids = {c: _mean_vec([pts[i] for i in groups[c]]) for c in c_ids}
    scatter = {
        c: sum(_dist(pts[i], centroids[c]) for i in groups[c]) / len(groups[c])
        for c in c_ids
    }
    db_terms: list[float] = []
    for ci in c_ids:
        worst = 0.0
        for cj in c_ids:
            if ci == cj:
                continue
            cd = _dist(centroids[ci], centroids[cj])
            ratio = (scatter[ci] + scatter[cj]) / cd if cd > 1e-12 else math.inf
            if ratio > worst:
                worst = ratio
        db_terms.append(worst if math.isfinite(worst) else 0.0)
    db_index = sum(db_terms) / len(db_terms) if db_terms else None
    return silhouette, db_index


def _tool_kmeans(args: dict[str, Any]) -> dict[str, Any]:
    pts = _parse_points(args.get("points"))
    k = int(args["k"])
    max_iter = int(args.get("max_iter", 100))
    seed = int(args.get("seed", 42))
    labels, centers, wcss, iters = _run_kmeans(pts, k, max_iter, seed)
    sil, db = _quality_metrics(pts, labels)
    counts = Counter(labels)
    return {
        "k": k,
        "point_count": len(pts),
        "iterations": iters,
        "wcss": round(wcss, 6),
        "silhouette_score": round(sil, 6) if sil is not None else None,
        "davies_bouldin_index": round(db, 6) if db is not None else None,
        "cluster_sizes": {str(c): counts[c] for c in sorted(counts)},
        "centroids": [[round(x, 6) for x in c] for c in centers],
        "labels": labels,
    }


def _tool_dbscan(args: dict[str, Any]) -> dict[str, Any]:
    pts = _parse_points(args.get("points"))
    eps = float(args["eps"])
    min_samples = int(args.get("min_samples", 3))
    if eps <= 0 or min_samples < 1:
        raise ValueError("eps must be > 0 and min_samples >= 1")
    eps_sq = eps * eps
    n = len(pts)

    def _region(idx: int) -> list[int]:
        return [j for j in range(n) if _dist_sq(pts[idx], pts[j]) <= eps_sq + 1e-12]

    labels = [-2] * n  # -2 unvisited, -1 noise
    core_points: set[int] = set()
    cluster_id = 0
    for i in range(n):
        if labels[i] != -2:
            continue
        nbrs = _region(i)
        if len(nbrs) < min_samples:
            labels[i] = -1
            continue
        core_points.add(i)
        labels[i] = cluster_id
        q: deque[int] = deque(x for x in nbrs if x != i)
        while q:
            cur = q.popleft()
            if labels[cur] == -1:
                labels[cur] = cluster_id
            if labels[cur] != -2:
                continue
            labels[cur] = cluster_id
            cur_nbrs = _region(cur)
            if len(cur_nbrs) >= min_samples:
                core_points.add(cur)
                for nb in cur_nbrs:
                    if labels[nb] in (-2, -1):
                        q.append(nb)
        cluster_id += 1

    noise_count = sum(1 for lbl in labels if lbl == -1)
    sil, db = _quality_metrics(pts, labels)
    counts = Counter(lbl for lbl in labels if lbl >= 0)
    return {
        "eps": eps,
        "min_samples": min_samples,
        "point_count": n,
        "cluster_count": cluster_id,
        "core_count": len(core_points),
        "noise_count": noise_count,
        "silhouette_score": round(sil, 6) if sil is not None else None,
        "davies_bouldin_index": round(db, 6) if db is not None else None,
        "cluster_sizes": {str(c): counts[c] for c in sorted(counts)},
        "labels": labels,
    }


def _tool_evaluate(args: dict[str, Any]) -> dict[str, Any]:
    pts = _parse_points(args.get("points"))
    raw_labels = args.get("labels")
    if not isinstance(raw_labels, list) or len(raw_labels) != len(pts):
        raise ValueError("labels must match length of points")
    labels = [int(x) for x in raw_labels]
    sil, db = _quality_metrics(pts, labels)
    counts = Counter(lbl for lbl in labels if lbl >= 0)
    return {
        "point_count": len(pts),
        "cluster_count": len(counts),
        "noise_count": sum(1 for x in labels if x < 0),
        "silhouette_score": round(sil, 6) if sil is not None else None,
        "davies_bouldin_index": round(db, 6) if db is not None else None,
        "cluster_sizes": {str(c): counts[c] for c in sorted(counts)},
    }


def _tool_elbow(args: dict[str, Any]) -> dict[str, Any]:
    pts = _parse_points(args.get("points"))
    k_min = max(1, int(args.get("k_min", 2)))
    k_max = min(len(pts), int(args.get("k_max", 6)))
    seed = int(args.get("seed", 42))
    if k_max < k_min:
        raise ValueError("k_max must be >= k_min and <= point_count")

    curve: list[dict[str, Any]] = []
    for k in range(k_min, k_max + 1):
        labels, _, wcss, _ = _run_kmeans(pts, k, 100, seed)
        sil, db = _quality_metrics(pts, labels)
        curve.append(
            {
                "k": k,
                "wcss": round(wcss, 6),
                "silhouette_score": round(sil, 6) if sil is not None else None,
                "davies_bouldin_index": round(db, 6) if db is not None else None,
            }
        )
    scored = [row for row in curve if row["silhouette_score"] is not None]
    best_k = max(scored, key=lambda r: r["silhouette_score"])["k"] if scored else k_min
    return {"recommended_k": best_k, "curve": curve}


_DISPATCH = {
    "kmeans_fit": _tool_kmeans,
    "dbscan_fit": _tool_dbscan,
    "evaluate_clustering": _tool_evaluate,
    "elbow_sweep": _tool_elbow,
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
    parser = argparse.ArgumentParser(prog="kmeans_dbscan_kit")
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
