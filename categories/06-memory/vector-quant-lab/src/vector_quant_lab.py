"""Pure-stdlib float vector similarity search and quantization benchmark."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-vector-quant-lab"

_VALID_METRICS = frozenset({"cosine", "dot", "l2"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "search_vectors",
        "description": "Search float vectors using cosine similarity, dot product, or L2 distance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array", "items": {"type": "object"}},
                "query": {"type": "array", "items": {"type": "number"}},
                "metric": {"type": "string", "enum": ["cosine", "dot", "l2"]},
                "top_k": {"type": "integer"},
            },
            "required": ["vectors", "query"],
        },
    },
    {
        "name": "quantize_int8",
        "description": "Apply symmetric int8 scalar quantization and report MSE, MAE, and compression ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array", "items": {"type": "object"}},
                "mode": {"type": "string", "enum": ["per_vector", "global"]},
                "include_quantized": {"type": "boolean"},
            },
            "required": ["vectors"],
        },
    },
    {
        "name": "quantize_binary",
        "description": "Apply 1-bit binary sign hashing and optionally rank against a query vector.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array", "items": {"type": "object"}},
                "query": {"type": "array", "items": {"type": "number"}},
                "top_k": {"type": "integer"},
            },
            "required": ["vectors"],
        },
    },
    {
        "name": "benchmark_quantization",
        "description": "Benchmark int8 and 1-bit binary recall@K drop, compression ratio, and MSE against float32.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array"},
                "k": {"type": "integer"},
                "metric": {"type": "string", "enum": ["cosine", "dot", "l2"]},
            },
            "required": ["vectors", "queries"],
        },
    },
    {
        "name": "vector_stats",
        "description": "Compute vector dimensionality, norm statistics, sparsity, and float32 byte footprint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["vectors"],
        },
    },
]


def _parse_float_vec(raw: Any, label: str) -> list[float]:
    """Validate and convert a sequence into a non-empty list of finite floats."""
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{label} must be a non-empty numeric array")
    vec = []
    for x in raw:
        val = float(x)
        if not math.isfinite(val):
            raise ValueError(f"{label} contains non-finite value: {x!r}")
        vec.append(val)
    return vec


def _normalize_vectors(vectors: list[dict[str, Any]]) -> tuple[list[tuple[str, list[float]]], int]:
    """Validate a vector collection and ensure uniform dimensionality."""
    if not isinstance(vectors, list) or not vectors:
        raise ValueError("vectors must be a non-empty list")
    out: list[tuple[str, list[float]]] = []
    seen: set[str] = set()
    dim: int | None = None
    for idx, raw in enumerate(vectors):
        if not isinstance(raw, dict):
            raise ValueError(f"Vector entry {idx} must be an object with 'id' and 'values'")
        vid = str(raw.get("id", f"v-{idx + 1}")).strip()
        if not vid or vid in seen:
            raise ValueError(f"Invalid or duplicate vector id: {vid!r}")
        seen.add(vid)
        vals = _parse_float_vec(raw.get("values", raw.get("vector")), f"vector {vid}")
        if dim is None:
            dim = len(vals)
        elif len(vals) != dim:
            raise ValueError(f"Dimension mismatch for {vid}: expected {dim}, got {len(vals)}")
        out.append((vid, vals))
    assert dim is not None
    return out, dim


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _norm(a: list[float]) -> float:
    return math.sqrt(sum(x * x for x in a))


def _cosine(a: list[float], b: list[float]) -> float:
    na = _norm(a)
    nb = _norm(b)
    if na == 0.0 or nb == 0.0:
        return 0.0
    return _dot(a, b) / (na * nb)


def _l2_dist(a: list[float], b: list[float]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _score_metric(a: list[float], b: list[float], metric: str) -> float:
    if metric == "cosine":
        return _cosine(a, b)
    if metric == "dot":
        return _dot(a, b)
    if metric == "l2":
        return -_l2_dist(a, b)
    raise ValueError(f"metric must be one of {sorted(_VALID_METRICS)}")


def _quantize_vec_int8(vec: list[float], scale: float) -> tuple[list[int], list[float]]:
    """Quantize a float vector symmetrically to [-127, 127] and return (codes, reconstructed)."""
    if scale <= 0.0:
        return [0] * len(vec), [0.0] * len(vec)
    codes = [max(-127, min(127, round(x / scale))) for x in vec]
    recon = [c * scale for c in codes]
    return codes, recon


def _sign_hash(vec: list[float]) -> int:
    """Pack floating-point signs (>= 0 -> 1, < 0 -> 0) into an integer bitset."""
    bits = 0
    for idx, val in enumerate(vec):
        if val >= 0.0:
            bits |= (1 << idx)
    return bits


def search_vectors(
    vectors: list[dict[str, Any]],
    query: list[float],
    metric: str = "cosine",
    top_k: int = 5,
) -> dict[str, Any]:
    """Exact brute-force top-K vector search."""
    if metric not in _VALID_METRICS:
        raise ValueError(f"metric must be one of {sorted(_VALID_METRICS)}")
    if top_k < 1:
        raise ValueError("top_k must be positive")
    items, dim = _normalize_vectors(vectors)
    q = _parse_float_vec(query, "query")
    if len(q) != dim:
        raise ValueError(f"Query dimension mismatch: expected {dim}, got {len(q)}")

    scored = []
    for vid, vec in items:
        raw_score = _score_metric(q, vec, metric)
        display_score = -raw_score if metric == "l2" else raw_score
        scored.append((raw_score, vid, display_score))
    scored.sort(key=lambda t: (-t[0], t[1]))
    top = scored[:top_k]
    return {
        "metric": metric,
        "dimension": dim,
        "corpus_size": len(items),
        "results": [
            {"rank": i, "id": vid, "score": round(disp, 6)}
            for i, (_, vid, disp) in enumerate(top, start=1)
        ],
    }


def quantize_int8(
    vectors: list[dict[str, Any]],
    mode: str = "per_vector",
    include_quantized: bool = False,
) -> dict[str, Any]:
    """Quantize float32 vectors to int8 and compute reconstruction error & compression ratio."""
    if mode not in ("per_vector", "global"):
        raise ValueError("mode must be 'per_vector' or 'global'")
    items, dim = _normalize_vectors(vectors)
    global_max = max(max(abs(x) for x in vec) for _, vec in items)
    global_scale = global_max / 127.0 if global_max > 0 else 1.0

    mse_sum = 0.0
    mae_sum = 0.0
    cos_sum = 0.0
    total_vals = len(items) * dim
    encoded: list[dict[str, Any]] = []

    for vid, vec in items:
        if mode == "per_vector":
            max_abs = max(abs(x) for x in vec)
            scale = max_abs / 127.0 if max_abs > 0 else 1.0
        else:
            scale = global_scale
        codes, recon = _quantize_vec_int8(vec, scale)
        mse_sum += sum((a - b) ** 2 for a, b in zip(vec, recon))
        mae_sum += sum(abs(a - b) for a, b in zip(vec, recon))
        cos_sum += _cosine(vec, recon)
        if include_quantized:
            encoded.append({"id": vid, "scale": round(scale, 8), "codes": codes})

    f32_bytes = len(items) * dim * 4
    i8_bytes = len(items) * dim + (len(items) * 4 if mode == "per_vector" else 4)
    out: dict[str, Any] = {
        "mode": mode,
        "vector_count": len(items),
        "dimension": dim,
        "float32_bytes": f32_bytes,
        "int8_bytes": i8_bytes,
        "compression_ratio": round(f32_bytes / max(1, i8_bytes), 4),
        "mse": round(mse_sum / total_vals, 8),
        "mae": round(mae_sum / total_vals, 8),
        "avg_cosine_fidelity": round(cos_sum / len(items), 6),
    }
    if include_quantized:
        out["quantized"] = encoded
    return out


def quantize_binary(
    vectors: list[dict[str, Any]],
    query: list[float] | None = None,
    top_k: int = 5,
) -> dict[str, Any]:
    """Encode float vectors as 1-bit sign hashes and optionally rank by Hamming similarity."""
    items, dim = _normalize_vectors(vectors)
    hashes = [(vid, _sign_hash(vec)) for vid, vec in items]
    f32_bytes = len(items) * dim * 4
    packed_bytes = len(items) * math.ceil(dim / 8)
    out: dict[str, Any] = {
        "vector_count": len(items),
        "dimension": dim,
        "float32_bytes": f32_bytes,
        "binary_bytes": packed_bytes,
        "compression_ratio": round(f32_bytes / max(1, packed_bytes), 4),
        "hex_width": math.ceil(dim / 4),
        "hashes": [{"id": vid, "hex": f"{h:0{math.ceil(dim / 4)}x}"} for vid, h in hashes[:25]],
    }
    if query is not None:
        q = _parse_float_vec(query, "query")
        if len(q) != dim:
            raise ValueError(f"Query dimension mismatch: expected {dim}, got {len(q)}")
        qh = _sign_hash(q)
        ranked = []
        for vid, h in hashes:
            dist = (qh ^ h).bit_count()
            ranked.append((dist, vid))
        ranked.sort(key=lambda t: (t[0], t[1]))
        out["results"] = [
            {
                "rank": i,
                "id": vid,
                "hamming_distance": dist,
                "hamming_similarity": round(1.0 - (dist / dim), 4),
            }
            for i, (dist, vid) in enumerate(ranked[: max(1, int(top_k))], start=1)
        ]
    return out


def benchmark_quantization(
    vectors: list[dict[str, Any]],
    queries: list[Any],
    k: int = 3,
    metric: str = "cosine",
) -> dict[str, Any]:
    """Compare int8 and 1-bit binary quantization Recall@K against exact float32 search."""
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    if metric not in _VALID_METRICS:
        raise ValueError(f"metric must be one of {sorted(_VALID_METRICS)}")
    items, dim = _normalize_vectors(vectors)
    eff_k = max(1, min(int(k), len(items)))

    # Precompute int8 reconstructed vectors and binary sign hashes.
    i8_vecs: list[tuple[str, list[float]]] = []
    bin_hashes: list[tuple[str, int]] = []
    mse_sum = 0.0
    for vid, vec in items:
        max_abs = max(abs(x) for x in vec)
        scale = max_abs / 127.0 if max_abs > 0 else 1.0
        _, recon = _quantize_vec_int8(vec, scale)
        i8_vecs.append((vid, recon))
        bin_hashes.append((vid, _sign_hash(vec)))
        mse_sum += sum((a - b) ** 2 for a, b in zip(vec, recon))

    i8_recalls: list[float] = []
    bin_recalls: list[float] = []
    for idx, q_raw in enumerate(queries):
        qv = q_raw.get("values") if isinstance(q_raw, dict) else q_raw
        q = _parse_float_vec(qv, f"query {idx}")
        if len(q) != dim:
            raise ValueError(f"Query {idx} dimension mismatch: expected {dim}, got {len(q)}")
        base_top = {
            vid for _, vid in sorted(((_score_metric(q, v, metric), vid) for vid, v in items), key=lambda t: (-t[0], t[1]))[:eff_k]
        }
        i8_top = {
            vid for _, vid in sorted(((_score_metric(q, v, metric), vid) for vid, v in i8_vecs), key=lambda t: (-t[0], t[1]))[:eff_k]
        }
        qh = _sign_hash(q)
        bin_top = {
            vid for _, vid in sorted((((qh ^ h).bit_count(), vid) for vid, h in bin_hashes), key=lambda t: (t[0], t[1]))[:eff_k]
        }
        i8_recalls.append(len(base_top.intersection(i8_top)) / eff_k)
        bin_recalls.append(len(base_top.intersection(bin_top)) / eff_k)

    f32_bytes = len(items) * dim * 4
    i8_bytes = len(items) * (dim + 4)
    bin_bytes = len(items) * math.ceil(dim / 8)
    n_q = len(queries)
    return {
        "k": eff_k,
        "metric": metric,
        "vector_count": len(items),
        "dimension": dim,
        "query_count": n_q,
        "float32_bytes": f32_bytes,
        "int8": {
            "bytes": i8_bytes,
            "compression_ratio": round(f32_bytes / max(1, i8_bytes), 4),
            "recall_at_k": round(sum(i8_recalls) / n_q, 4),
            "recall_drop": round(1.0 - (sum(i8_recalls) / n_q), 4),
            "mse": round(mse_sum / (len(items) * dim), 8),
        },
        "binary_1bit": {
            "bytes": bin_bytes,
            "compression_ratio": round(f32_bytes / max(1, bin_bytes), 4),
            "recall_at_k": round(sum(bin_recalls) / n_q, 4),
            "recall_drop": round(1.0 - (sum(bin_recalls) / n_q), 4),
        },
    }


def vector_stats(vectors: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute vector norms, sparsity ratio, value bounds, and memory footprint."""
    items, dim = _normalize_vectors(vectors)
    norms = [_norm(vec) for _, vec in items]
    all_vals = [x for _, vec in items for x in vec]
    zeros = sum(1 for x in all_vals if x == 0.0)
    return {
        "vector_count": len(items),
        "dimension": dim,
        "float32_bytes": len(items) * dim * 4,
        "min_value": round(min(all_vals), 6),
        "max_value": round(max(all_vals), 6),
        "sparsity_ratio": round(zeros / len(all_vals), 4),
        "norm_min": round(min(norms), 6),
        "norm_max": round(max(norms), 6),
        "norm_mean": round(sum(norms) / len(norms), 6),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "search_vectors":
            result = search_vectors(
                args["vectors"],
                args["query"],
                metric=str(args.get("metric", "cosine")),
                top_k=int(args.get("top_k", 5)),
            )
        elif tool_name == "quantize_int8":
            result = quantize_int8(
                args["vectors"],
                mode=str(args.get("mode", "per_vector")),
                include_quantized=bool(args.get("include_quantized", False)),
            )
        elif tool_name == "quantize_binary":
            result = quantize_binary(
                args["vectors"],
                query=args.get("query"),
                top_k=int(args.get("top_k", 5)),
            )
        elif tool_name == "benchmark_quantization":
            result = benchmark_quantization(
                args["vectors"],
                args["queries"],
                k=int(args.get("k", 3)),
                metric=str(args.get("metric", "cosine")),
            )
        elif tool_name == "vector_stats":
            result = vector_stats(args["vectors"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Vector similarity and quantization benchmark")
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
