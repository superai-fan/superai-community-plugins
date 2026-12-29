"""Vector index capacity planner for Flat, HNSW, and IVF-PQ memory, sharding, latency, and recall trade-offs."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-rag-index-budget"

BYTES_PER_DIM = {
    "fp32": 4.0,
    "fp16": 2.0,
    "int8": 1.0,
    "binary": 0.125,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_index_memory",
        "description": "Estimate RAM footprint, quantization savings, and approximate query latency for a vector index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "num_vectors": {"type": "integer"},
                "dimensions": {"type": "integer"},
                "index_type": {"type": "string", "default": "hnsw"},
                "quantization": {"type": "string", "default": "fp16"},
                "hnsw_m": {"type": "integer", "default": 16},
                "pq_subvectors": {"type": "integer", "default": 64},
                "metadata_bytes_per_doc": {"type": "integer", "default": 256},
            },
            "required": ["num_vectors", "dimensions"],
        },
    },
    {
        "name": "compare_index_strategies",
        "description": "Compare Flat, HNSW, and IVF-PQ options side-by-side for memory, latency, build time, and recall.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "num_vectors": {"type": "integer"},
                "dimensions": {"type": "integer"},
                "quantization": {"type": "string", "default": "fp16"},
                "hnsw_m": {"type": "integer", "default": 16},
                "metadata_bytes_per_doc": {"type": "integer", "default": 256},
            },
            "required": ["num_vectors", "dimensions"],
        },
    },
    {
        "name": "plan_shard_layout",
        "description": "Compute shard counts, replication memory, and node counts under a max RAM per shard limit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "num_vectors": {"type": "integer"},
                "dimensions": {"type": "integer"},
                "index_type": {"type": "string", "default": "hnsw"},
                "quantization": {"type": "string", "default": "fp16"},
                "max_shard_gb": {"type": "number", "default": 8.0},
                "replicas": {"type": "integer", "default": 2},
                "headroom_factor": {"type": "number", "default": 1.3},
            },
            "required": ["num_vectors", "dimensions"],
        },
    },
    {
        "name": "recommend_index_config",
        "description": "Recommend an index type and quantization meeting memory, recall, and latency constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "num_vectors": {"type": "integer"},
                "dimensions": {"type": "integer"},
                "max_memory_gb": {"type": "number", "default": 8.0},
                "min_recall": {"type": "number", "default": 0.92},
                "max_p95_ms": {"type": "number", "default": 25.0},
            },
            "required": ["num_vectors", "dimensions"],
        },
    },
]


def _validate_base(num_vectors: int, dimensions: int, quantization: str) -> tuple[int, int, str]:
    n = int(num_vectors)
    d = int(dimensions)
    q = quantization.lower()
    if n <= 0 or d <= 0:
        raise ValueError("num_vectors and dimensions must be positive integers")
    if q not in BYTES_PER_DIM:
        raise ValueError(f"unsupported quantization '{quantization}'; expected one of {tuple(BYTES_PER_DIM)}")
    return n, d, q


def estimate_index_memory(
    num_vectors: int,
    dimensions: int,
    index_type: str = "hnsw",
    quantization: str = "fp16",
    hnsw_m: int = 16,
    pq_subvectors: int = 64,
    metadata_bytes_per_doc: int = 256,
) -> dict[str, Any]:
    """Model memory bytes, approximate recall, p95 latency, and build time."""
    n, d, q = _validate_base(num_vectors, dimensions, quantization)
    kind = index_type.lower()
    if kind not in ("flat", "hnsw", "ivf_pq"):
        raise ValueError("index_type must be one of: flat, hnsw, ivf_pq")

    raw_fp32_bytes = n * d * 4.0
    if kind == "ivf_pq":
        # Each subvector is encoded to 1 byte code + 4-byte list pointer overhead.
        sub = max(4, min(d, int(pq_subvectors)))
        nlist = max(16, int(math.sqrt(n)))
        vec_bytes = n * (sub + 4.0)
        struct_bytes = nlist * d * 4.0
        est_recall = 0.87 if sub >= 64 else 0.80
        est_latency = 4.0 + 0.8 * math.log10(max(10.0, n))
        build_sec = (n * d) / 4_000_000.0
    else:
        bpd = BYTES_PER_DIM[q]
        vec_bytes = n * d * bpd
        if kind == "hnsw":
            m = max(4, min(64, int(hnsw_m)))
            struct_bytes = n * m * 2.0 * 4.5  # graph neighbor links + level overhead
            base_recall = 0.96 if m >= 16 else 0.91
            q_pen = 0.0 if q in ("fp32", "fp16") else (0.015 if q == "int8" else 0.06)
            est_recall = max(0.7, base_recall - q_pen)
            est_latency = 1.8 + 1.4 * math.log10(max(10.0, n))
            build_sec = (n * d * (m / 16.0)) / 1_500_000.0
        else:
            struct_bytes = 0.0
            est_recall = 1.0 if q in ("fp32", "fp16") else (0.985 if q == "int8" else 0.92)
            est_latency = (n * d) / 12_000_000.0
            build_sec = (n * d) / 18_000_000.0

    meta_bytes = n * max(0, int(metadata_bytes_per_doc))
    total_bytes = vec_bytes + struct_bytes + meta_bytes
    total_gb = total_bytes / (1024.0**3)
    compression = (raw_fp32_bytes / max(1.0, vec_bytes)) if kind != "flat" or q != "fp32" else 1.0
    return {
        "plugin_id": PLUGIN_ID,
        "num_vectors": n,
        "dimensions": d,
        "index_type": kind,
        "quantization": q,
        "vector_memory_gb": round(vec_bytes / (1024.0**3), 4),
        "structure_overhead_gb": round(struct_bytes / (1024.0**3), 4),
        "metadata_memory_gb": round(meta_bytes / (1024.0**3), 4),
        "total_memory_gb": round(total_gb, 4),
        "total_memory_mb": round(total_bytes / (1024.0**2), 2),
        "vector_compression_ratio": round(compression, 2),
        "estimated_recall_at_10": round(est_recall, 4),
        "estimated_p95_latency_ms": round(est_latency, 2),
        "estimated_build_seconds": round(build_sec, 2),
    }


def compare_index_strategies(
    num_vectors: int,
    dimensions: int,
    quantization: str = "fp16",
    hnsw_m: int = 16,
    metadata_bytes_per_doc: int = 256,
) -> dict[str, Any]:
    """Compare Flat, HNSW, and IVF-PQ sizing side by side."""
    options = [
        estimate_index_memory(num_vectors, dimensions, "flat", quantization, hnsw_m, 64, metadata_bytes_per_doc),
        estimate_index_memory(num_vectors, dimensions, "hnsw", quantization, hnsw_m, 64, metadata_bytes_per_doc),
        estimate_index_memory(num_vectors, dimensions, "ivf_pq", quantization, hnsw_m, 64, metadata_bytes_per_doc),
    ]
    smallest = min(options, key=lambda o: o["total_memory_gb"])["index_type"]
    fastest = min(options, key=lambda o: o["estimated_p95_latency_ms"])["index_type"]
    return {
        "plugin_id": PLUGIN_ID,
        "num_vectors": int(num_vectors),
        "dimensions": int(dimensions),
        "smallest_memory": smallest,
        "lowest_latency": fastest,
        "options": options,
    }


def plan_shard_layout(
    num_vectors: int,
    dimensions: int,
    index_type: str = "hnsw",
    quantization: str = "fp16",
    max_shard_gb: float = 8.0,
    replicas: int = 2,
    headroom_factor: float = 1.3,
) -> dict[str, Any]:
    """Plan shard count, per-shard RAM, and total replicated cluster memory."""
    est = estimate_index_memory(num_vectors, dimensions, index_type=index_type, quantization=quantization)
    cap_gb = max(0.5, float(max_shard_gb))
    factor = max(1.0, float(headroom_factor))
    reps = max(1, int(replicas))

    effective_gb = est["total_memory_gb"] * factor
    shards = max(1, int(math.ceil(effective_gb / cap_gb)))
    vectors_per_shard = int(math.ceil(int(num_vectors) / shards))
    ram_per_shard_gb = effective_gb / shards
    total_cluster_gb = effective_gb * reps
    return {
        "plugin_id": PLUGIN_ID,
        "index_type": est["index_type"],
        "quantization": est["quantization"],
        "raw_index_gb": est["total_memory_gb"],
        "headroom_adjusted_gb": round(effective_gb, 4),
        "max_shard_gb": cap_gb,
        "primary_shards": shards,
        "replicas": reps,
        "total_shard_copies": shards * reps,
        "vectors_per_shard": vectors_per_shard,
        "ram_per_shard_gb": round(ram_per_shard_gb, 4),
        "total_cluster_ram_gb": round(total_cluster_gb, 4),
    }


def recommend_index_config(
    num_vectors: int,
    dimensions: int,
    max_memory_gb: float = 8.0,
    min_recall: float = 0.92,
    max_p95_ms: float = 25.0,
) -> dict[str, Any]:
    """Select the lowest-memory index+quantization pair satisfying recall and latency targets."""
    candidates: list[dict[str, Any]] = []
    for kind, quant in (
        ("flat", "fp32"),
        ("flat", "fp16"),
        ("hnsw", "fp32"),
        ("hnsw", "fp16"),
        ("hnsw", "int8"),
        ("ivf_pq", "int8"),
    ):
        candidates.append(estimate_index_memory(num_vectors, dimensions, index_type=kind, quantization=quant))

    feasible = [
        c for c in candidates
        if c["total_memory_gb"] <= float(max_memory_gb)
        and c["estimated_recall_at_10"] >= float(min_recall)
        and c["estimated_p95_latency_ms"] <= float(max_p95_ms)
    ]
    if feasible:
        chosen = min(feasible, key=lambda c: (c["total_memory_gb"], c["estimated_p95_latency_ms"]))
        met = True
    else:
        chosen = max(candidates, key=lambda c: (c["estimated_recall_at_10"], -c["total_memory_gb"]))
        met = False

    return {
        "plugin_id": PLUGIN_ID,
        "constraints_met": met,
        "recommended": {
            "index_type": chosen["index_type"],
            "quantization": chosen["quantization"],
            "total_memory_gb": chosen["total_memory_gb"],
            "estimated_recall_at_10": chosen["estimated_recall_at_10"],
            "estimated_p95_latency_ms": chosen["estimated_p95_latency_ms"],
        },
        "feasible_count": len(feasible),
        "candidates_checked": len(candidates),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "estimate_index_memory":
        return estimate_index_memory(
            num_vectors=int(args["num_vectors"]),
            dimensions=int(args["dimensions"]),
            index_type=str(args.get("index_type", "hnsw")),
            quantization=str(args.get("quantization", "fp16")),
            hnsw_m=int(args.get("hnsw_m", 16)),
            pq_subvectors=int(args.get("pq_subvectors", 64)),
            metadata_bytes_per_doc=int(args.get("metadata_bytes_per_doc", 256)),
        )
    if name == "compare_index_strategies":
        return compare_index_strategies(
            num_vectors=int(args["num_vectors"]),
            dimensions=int(args["dimensions"]),
            quantization=str(args.get("quantization", "fp16")),
            hnsw_m=int(args.get("hnsw_m", 16)),
            metadata_bytes_per_doc=int(args.get("metadata_bytes_per_doc", 256)),
        )
    if name == "plan_shard_layout":
        return plan_shard_layout(
            num_vectors=int(args["num_vectors"]),
            dimensions=int(args["dimensions"]),
            index_type=str(args.get("index_type", "hnsw")),
            quantization=str(args.get("quantization", "fp16")),
            max_shard_gb=float(args.get("max_shard_gb", 8.0)),
            replicas=int(args.get("replicas", 2)),
            headroom_factor=float(args.get("headroom_factor", 1.3)),
        )
    if name == "recommend_index_config":
        return recommend_index_config(
            num_vectors=int(args["num_vectors"]),
            dimensions=int(args["dimensions"]),
            max_memory_gb=float(args.get("max_memory_gb", 8.0)),
            min_recall=float(args.get("min_recall", 0.92)),
            max_p95_ms=float(args.get("max_p95_ms", 25.0)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Vector Index Memory, Latency & Recall Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
