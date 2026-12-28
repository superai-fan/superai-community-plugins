"""Pure-Python Random-Hyperplane LSH approximate cosine nearest-neighbor index."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-lsh-cosine-index"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_index",
        "description": "Build a multi-table random-hyperplane LSH index and report bucket stats.",
        "parameters": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array"},
                "num_tables": {"type": "integer", "default": 4},
                "num_bits": {"type": "integer", "default": 6},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["vectors"],
        },
    },
    {
        "name": "query_approx",
        "description": "Query top-K approximate cosine neighbors with optional multi-probe expansion.",
        "parameters": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array"},
                "query": {"type": "array"},
                "k": {"type": "integer", "default": 3},
                "num_tables": {"type": "integer", "default": 4},
                "num_bits": {"type": "integer", "default": 6},
                "num_probes": {"type": "integer", "default": 2},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["vectors", "query"],
        },
    },
    {
        "name": "evaluate_recall",
        "description": "Evaluate LSH recall@K and candidate reduction ratio versus exact brute-force cosine search.",
        "parameters": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array"},
                "queries": {"type": "array"},
                "k": {"type": "integer", "default": 3},
                "num_tables": {"type": "integer", "default": 4},
                "num_bits": {"type": "integer", "default": 6},
                "num_probes": {"type": "integer", "default": 2},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["vectors", "queries"],
        },
    },
    {
        "name": "tune_multiprobe",
        "description": "Sweep (num_tables, num_probes) to hit target_recall with minimal candidate fraction.",
        "parameters": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array"},
                "queries": {"type": "array"},
                "k": {"type": "integer", "default": 3},
                "target_recall": {"type": "number", "default": 0.85},
                "num_bits": {"type": "integer", "default": 6},
                "table_options": {"type": "array", "default": [2, 4, 6]},
                "probe_options": {"type": "array", "default": [1, 2, 4]},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["vectors", "queries"],
        },
    },
    {
        "name": "explain_hash",
        "description": "Show hyperplane projections, binary signatures, and Hamming distance between vectors.",
        "parameters": {
            "type": "object",
            "properties": {
                "vec_a": {"type": "array"},
                "vec_b": {"type": "array"},
                "num_tables": {"type": "integer", "default": 2},
                "num_bits": {"type": "integer", "default": 6},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["vec_a"],
        },
    },
]


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return dot / (na * nb)


def _normalize_vectors(raw: Any) -> tuple[list[dict[str, Any]], int]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("vectors must be a non-empty list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    dim: int | None = None
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"vectors[{idx}] must be an object")
        vid = str(item.get("id", f"v_{idx}")).strip()
        if not vid or vid in seen:
            raise ValueError(f"invalid or duplicate vector id at index {idx}")
        seen.add(vid)
        vec = [float(x) for x in item.get("vec", [])]
        if not vec:
            raise ValueError(f"vectors[{idx}].vec cannot be empty")
        if dim is None:
            dim = len(vec)
        elif len(vec) != dim:
            raise ValueError("all vectors must share the same dimension")
        out.append({"id": vid, "vec": vec})
    return out, dim or 0


class _HyperplaneLSH:
    """Multi-table random-hyperplane LSH index with 1-bit multi-probe expansion."""

    def __init__(self, dim: int, num_tables: int = 4, num_bits: int = 6, seed: int = 42) -> None:
        if num_tables < 1 or num_bits < 1:
            raise ValueError("num_tables and num_bits must be >= 1")
        self.dim = dim
        self.num_tables = num_tables
        self.num_bits = num_bits
        rng = random.Random(seed)
        self.planes: list[list[list[float]]] = [
            [[rng.gauss(0.0, 1.0) for _ in range(dim)] for _ in range(num_bits)]
            for _ in range(num_tables)
        ]
        self.tables: list[dict[int, list[str]]] = [defaultdict(list) for _ in range(num_tables)]
        self.vectors: dict[str, list[float]] = {}

    def _signature(self, vec: list[float], table_idx: int) -> tuple[int, list[float]]:
        sig = 0
        projs: list[float] = []
        for bit_i, plane in enumerate(self.planes[table_idx]):
            dot = sum(v * p for v, p in zip(vec, plane))
            projs.append(dot)
            if dot >= 0.0:
                sig |= 1 << bit_i
        return sig, projs

    def add(self, vid: str, vec: list[float]) -> None:
        self.vectors[vid] = vec
        for t in range(self.num_tables):
            sig, _ = self._signature(vec, t)
            self.tables[t][sig].append(vid)

    def _probe_buckets(self, sig: int, projs: list[float], num_probes: int) -> list[int]:
        probes = [sig]
        if num_probes <= 1:
            return probes
        # Flip bits ordered by smallest |projection| margin first.
        flip_order = sorted(range(self.num_bits), key=lambda bi: abs(projs[bi]))
        for bi in flip_order:
            if len(probes) >= num_probes:
                break
            probes.append(sig ^ (1 << bi))
        return probes

    def query(self, vec: list[float], k: int = 3, num_probes: int = 1) -> tuple[list[dict[str, Any]], int]:
        candidates: set[str] = set()
        for t in range(self.num_tables):
            sig, projs = self._signature(vec, t)
            for bucket in self._probe_buckets(sig, projs, num_probes):
                candidates.update(self.tables[t].get(bucket, []))
        scored = [
            {"id": cid, "cosine": round(_cosine(vec, self.vectors[cid]), 6)}
            for cid in candidates
        ]
        scored.sort(key=lambda x: (-x["cosine"], x["id"]))
        return scored[:k], len(candidates)

    def stats(self) -> dict[str, Any]:
        bucket_sizes = [len(b) for tbl in self.tables for b in tbl.values()]
        total_buckets = self.num_tables * (1 << self.num_bits)
        used_buckets = len(bucket_sizes)
        return {
            "vector_count": len(self.vectors),
            "dimensions": self.dim,
            "num_tables": self.num_tables,
            "num_bits": self.num_bits,
            "used_buckets": used_buckets,
            "avg_bucket_size": round(sum(bucket_sizes) / float(max(1, used_buckets)), 4),
            "max_bucket_size": max(bucket_sizes, default=0),
            "occupancy_ratio": round(used_buckets / float(max(1, total_buckets)), 4),
        }


def _evaluate_index(idx: _HyperplaneLSH, queries: list[list[float]], k: int, num_probes: int) -> dict[str, Any]:
    n = len(idx.vectors)
    recalls: list[float] = []
    cand_counts: list[int] = []
    for q in queries:
        bf = sorted(
            ((_cosine(q, v), vid) for vid, v in idx.vectors.items()),
            key=lambda x: (-x[0], x[1]),
        )[:k]
        bf_ids = {vid for _, vid in bf}
        approx, c_cnt = idx.query(q, k=k, num_probes=num_probes)
        approx_ids = {r["id"] for r in approx}
        recalls.append(len(bf_ids & approx_ids) / float(max(1, len(bf_ids))))
        cand_counts.append(c_cnt)
    avg_recall = sum(recalls) / float(len(recalls))
    avg_cands = sum(cand_counts) / float(len(cand_counts))
    return {
        "query_count": len(queries),
        "k": k,
        "num_tables": idx.num_tables,
        "num_bits": idx.num_bits,
        "num_probes": num_probes,
        "recall_at_k": round(avg_recall, 4),
        "avg_candidates_scanned": round(avg_cands, 2),
        "candidate_fraction": round(avg_cands / float(max(1, n)), 4),
    }


def _tool_build_index(args: dict[str, Any]) -> dict[str, Any]:
    vecs, dim = _normalize_vectors(args.get("vectors"))
    idx = _HyperplaneLSH(dim, int(args.get("num_tables", 4)), int(args.get("num_bits", 6)), int(args.get("seed", 42)))
    for v in vecs:
        idx.add(v["id"], v["vec"])
    return idx.stats()


def _tool_query_approx(args: dict[str, Any]) -> dict[str, Any]:
    vecs, dim = _normalize_vectors(args.get("vectors"))
    query = [float(x) for x in args.get("query", [])]
    if len(query) != dim:
        raise ValueError(f"query length must equal vector dimension {dim}")
    k = max(1, int(args.get("k", 3)))
    num_probes = max(1, int(args.get("num_probes", 2)))
    idx = _HyperplaneLSH(dim, int(args.get("num_tables", 4)), int(args.get("num_bits", 6)), int(args.get("seed", 42)))
    for v in vecs:
        idx.add(v["id"], v["vec"])
    hits, scanned = idx.query(query, k=k, num_probes=num_probes)
    return {
        "k": k,
        "num_probes": num_probes,
        "candidates_scanned": scanned,
        "total_vectors": len(vecs),
        "candidate_fraction": round(scanned / float(len(vecs)), 4),
        "neighbors": hits,
    }


def _tool_evaluate_recall(args: dict[str, Any]) -> dict[str, Any]:
    vecs, dim = _normalize_vectors(args.get("vectors"))
    queries = [[float(x) for x in q] for q in args.get("queries", [])]
    if not queries or any(len(q) != dim for q in queries):
        raise ValueError(f"queries must be non-empty list of dimension-{dim} vectors")
    idx = _HyperplaneLSH(dim, int(args.get("num_tables", 4)), int(args.get("num_bits", 6)), int(args.get("seed", 42)))
    for v in vecs:
        idx.add(v["id"], v["vec"])
    return _evaluate_index(idx, queries, max(1, int(args.get("k", 3))), max(1, int(args.get("num_probes", 2))))


def _tool_tune_multiprobe(args: dict[str, Any]) -> dict[str, Any]:
    vecs, dim = _normalize_vectors(args.get("vectors"))
    queries = [[float(x) for x in q] for q in args.get("queries", [])]
    if not queries or any(len(q) != dim for q in queries):
        raise ValueError(f"queries must be non-empty list of dimension-{dim} vectors")
    k = max(1, int(args.get("k", 3)))
    target_recall = float(args.get("target_recall", 0.85))
    num_bits = int(args.get("num_bits", 6))
    t_opts = [int(t) for t in args.get("table_options", [2, 4, 6])]
    p_opts = [int(p) for p in args.get("probe_options", [1, 2, 4])]
    seed = int(args.get("seed", 42))

    rows = []
    for nt in t_opts:
        idx = _HyperplaneLSH(dim, nt, num_bits, seed)
        for v in vecs:
            idx.add(v["id"], v["vec"])
        for np in p_opts:
            rows.append(_evaluate_index(idx, queries, k, np))
    meeting = [r for r in rows if r["recall_at_k"] >= target_recall]
    best = min(meeting, key=lambda r: (r["candidate_fraction"], r["num_tables"], r["num_probes"])) if meeting else max(rows, key=lambda r: (r["recall_at_k"], -r["candidate_fraction"]))
    return {"target_recall": target_recall, "target_met": bool(meeting), "recommended": best, "results": rows}


def _tool_explain_hash(args: dict[str, Any]) -> dict[str, Any]:
    vec_a = [float(x) for x in args.get("vec_a", [])]
    if not vec_a:
        raise ValueError("vec_a must be non-empty")
    vec_b_raw = args.get("vec_b")
    vec_b = [float(x) for x in vec_b_raw] if isinstance(vec_b_raw, list) and vec_b_raw else None
    if vec_b is not None and len(vec_b) != len(vec_a):
        raise ValueError("vec_b must match dimension of vec_a")
    nt = max(1, int(args.get("num_tables", 2)))
    nb = max(1, int(args.get("num_bits", 6)))
    idx = _HyperplaneLSH(len(vec_a), nt, nb, int(args.get("seed", 42)))

    tables_out = []
    for t in range(nt):
        sig_a, proj_a = idx._signature(vec_a, t)
        entry: dict[str, Any] = {
            "table": t,
            "bits_a": format(sig_a, f"0{nb}b"),
            "projections_a": [round(p, 4) for p in proj_a],
        }
        if vec_b is not None:
            sig_b, _ = idx._signature(vec_b, t)
            entry["bits_b"] = format(sig_b, f"0{nb}b")
            entry["hamming_distance"] = (sig_a ^ sig_b).bit_count()
            entry["exact_collision"] = sig_a == sig_b
        tables_out.append(entry)
    result: dict[str, Any] = {"dimensions": len(vec_a), "tables": tables_out}
    if vec_b is not None:
        result["cosine_similarity"] = round(_cosine(vec_a, vec_b), 6)
    return result


_HANDLERS = {
    "build_index": _tool_build_index,
    "query_approx": _tool_query_approx,
    "evaluate_recall": _tool_evaluate_recall,
    "tune_multiprobe": _tool_tune_multiprobe,
    "explain_hash": _tool_explain_hash,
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
    parser = argparse.ArgumentParser(description="Random-Hyperplane LSH Index CLI")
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
