"""Vector Embedding & Index Storage Cost Planner (superai-embed-cost-planner).

Pure Python 3.12 stdlib MCP plugin estimating chunking, initial and churn
re-embedding fees, and HNSW/IVF/Flat vector index RAM and disk footprints across
dimensions (384-3072) and FP32/FP16/INT8/binary quantization.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-embed-cost-planner"

BYTES_PER_DIM: dict[str, float] = {
    "fp32": 4.0,
    "fp16": 2.0,
    "bf16": 2.0,
    "int8": 1.0,
    "int4": 0.5,
    "binary": 0.125,
}

RECALL_RETENTION_EST: dict[str, float] = {
    "fp32": 1.0,
    "fp16": 0.998,
    "bf16": 0.997,
    "int8": 0.985,
    "int4": 0.945,
    "binary": 0.86,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_embedding_fees",
        "description": (
            "Estimate chunk counts, initial corpus embedding cost, monthly churn "
            "re-embedding cost, and query embedding spend."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_corpus_tokens": {"type": "number", "minimum": 0},
                "chunk_size_tokens": {"type": "integer", "minimum": 32, "default": 512},
                "chunk_overlap_tokens": {"type": "integer", "minimum": 0, "default": 64},
                "embed_cost_per_1m_tokens": {"type": "number", "minimum": 0, "default": 0.02},
                "monthly_churn_ratio": {"type": "number", "minimum": 0, "maximum": 5.0, "default": 0.1},
                "monthly_queries": {"type": "number", "minimum": 0, "default": 100000},
                "avg_query_tokens": {"type": "number", "minimum": 0, "default": 32},
                "batch_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.9, "default": 0.0},
            },
            "required": ["total_corpus_tokens"],
        },
    },
    {
        "name": "estimate_index_footprint",
        "description": (
            "Calculate RAM, disk footprint, graph/IVF overhead, and monthly hosting "
            "cost for a vector index across dimensions and quantization formats."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "vector_count": {"type": "integer", "minimum": 1},
                "dimensions": {"type": "integer", "minimum": 64, "maximum": 8192, "default": 1536},
                "index_type": {"type": "string", "enum": ["flat", "hnsw", "ivf"], "default": "hnsw"},
                "quantization": {
                    "type": "string",
                    "enum": ["fp32", "fp16", "bf16", "int8", "int4", "binary"],
                    "default": "fp32",
                },
                "hnsw_m": {"type": "integer", "minimum": 4, "maximum": 128, "default": 16},
                "metadata_bytes_per_vector": {"type": "integer", "minimum": 0, "default": 256},
                "ram_cost_per_gb_month_usd": {"type": "number", "minimum": 0, "default": 4.5},
                "disk_cost_per_gb_month_usd": {"type": "number", "minimum": 0, "default": 0.12},
                "replicas": {"type": "integer", "minimum": 1, "default": 1},
            },
            "required": ["vector_count"],
        },
    },
    {
        "name": "compare_quantization_options",
        "description": (
            "Compare RAM, disk, monthly hosting cost, savings vs FP32, and approximate "
            "recall retention across quantization formats."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "vector_count": {"type": "integer", "minimum": 1},
                "dimensions": {"type": "integer", "minimum": 64, "maximum": 8192, "default": 1536},
                "index_type": {"type": "string", "enum": ["flat", "hnsw", "ivf"], "default": "hnsw"},
                "quantizations": {"type": "array", "items": {"type": "string"}},
                "ram_cost_per_gb_month_usd": {"type": "number", "minimum": 0, "default": 4.5},
                "disk_cost_per_gb_month_usd": {"type": "number", "minimum": 0, "default": 0.12},
                "replicas": {"type": "integer", "minimum": 1, "default": 1},
            },
            "required": ["vector_count"],
        },
    },
    {
        "name": "plan_rag_index_budget",
        "description": (
            "Generate a 12-month RAG vector embedding and storage TCO plan combining "
            "ingestion, churn, queries, and index hosting."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_corpus_tokens": {"type": "number", "minimum": 0},
                "dimensions": {"type": "integer", "minimum": 64, "maximum": 8192, "default": 1536},
                "chunk_size_tokens": {"type": "integer", "minimum": 32, "default": 512},
                "chunk_overlap_tokens": {"type": "integer", "minimum": 0, "default": 64},
                "embed_cost_per_1m_tokens": {"type": "number", "minimum": 0, "default": 0.02},
                "monthly_churn_ratio": {"type": "number", "minimum": 0, "maximum": 5.0, "default": 0.1},
                "monthly_queries": {"type": "number", "minimum": 0, "default": 100000},
                "index_type": {"type": "string", "enum": ["flat", "hnsw", "ivf"], "default": "hnsw"},
                "quantization": {"type": "string", "default": "int8"},
                "horizon_months": {"type": "integer", "minimum": 1, "maximum": 36, "default": 12},
                "replicas": {"type": "integer", "minimum": 1, "default": 1},
            },
            "required": ["total_corpus_tokens"],
        },
    },
]

_GIB = 1024.0 ** 3


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def estimate_embedding_fees(
    total_corpus_tokens: float,
    chunk_size_tokens: int = 512,
    chunk_overlap_tokens: int = 64,
    embed_cost_per_1m_tokens: float = 0.02,
    monthly_churn_ratio: float = 0.1,
    monthly_queries: float = 100_000.0,
    avg_query_tokens: float = 32.0,
    batch_discount_rate: float = 0.0,
) -> dict[str, Any]:
    """Estimate chunk volume, initial embedding, churn re-embedding, and query fees."""
    corpus_tok = _num(total_corpus_tokens, "total_corpus_tokens", minimum=0.0)
    chunk_sz = int(_num(chunk_size_tokens, "chunk_size_tokens", minimum=32))
    overlap = int(_num(chunk_overlap_tokens, "chunk_overlap_tokens", minimum=0))
    if overlap >= chunk_sz:
        raise ValueError("'chunk_overlap_tokens' must be < 'chunk_size_tokens'.")
    rate = _num(embed_cost_per_1m_tokens, "embed_cost_per_1m_tokens", minimum=0.0)
    churn = _num(monthly_churn_ratio, "monthly_churn_ratio", minimum=0.0, maximum=5.0)
    queries = _num(monthly_queries, "monthly_queries", minimum=0.0)
    q_tok = _num(avg_query_tokens, "avg_query_tokens", minimum=0.0)
    batch_disc = _num(batch_discount_rate, "batch_discount_rate", minimum=0.0, maximum=0.9)

    stride = chunk_sz - overlap
    chunk_count = int(math.ceil(corpus_tok / stride)) if corpus_tok > 0 else 0
    effective_tokens = corpus_tok * (chunk_sz / stride) if corpus_tok > 0 else 0.0
    bulk_rate = rate * (1.0 - batch_disc)

    initial_cost = (effective_tokens / 1_000_000.0) * bulk_rate
    monthly_churn_cost = initial_cost * churn
    monthly_query_tokens = queries * q_tok
    monthly_query_cost = (monthly_query_tokens / 1_000_000.0) * rate

    return {
        "plugin_id": PLUGIN_ID,
        "chunk_size_tokens": chunk_sz,
        "chunk_overlap_tokens": overlap,
        "estimated_chunks": chunk_count,
        "effective_indexed_tokens": round(effective_tokens, 0),
        "overlap_amplification_factor": round(chunk_sz / stride, 3),
        "initial_ingest_cost_usd": round(initial_cost, 4),
        "monthly_churn_reembed_cost_usd": round(monthly_churn_cost, 4),
        "monthly_query_embed_cost_usd": round(monthly_query_cost, 4),
        "monthly_recurring_embed_usd": round(monthly_churn_cost + monthly_query_cost, 4),
    }


def estimate_index_footprint(
    vector_count: int,
    dimensions: int = 1536,
    index_type: str = "hnsw",
    quantization: str = "fp32",
    hnsw_m: int = 16,
    metadata_bytes_per_vector: int = 256,
    ram_cost_per_gb_month_usd: float = 4.5,
    disk_cost_per_gb_month_usd: float = 0.12,
    replicas: int = 1,
) -> dict[str, Any]:
    """Calculate RAM/disk usage and monthly hosting cost for a vector index."""
    n_vec = int(_num(vector_count, "vector_count", minimum=1))
    dims = int(_num(dimensions, "dimensions", minimum=64, maximum=8192))
    idx_type = index_type.lower().strip()
    if idx_type not in {"flat", "hnsw", "ivf"}:
        raise ValueError(f"Unsupported index_type: {index_type!r}.")
    quant = quantization.lower().strip()
    if quant not in BYTES_PER_DIM:
        raise ValueError(f"Unsupported quantization: {quantization!r}.")
    m_param = int(_num(hnsw_m, "hnsw_m", minimum=4, maximum=128))
    meta_bytes = int(_num(metadata_bytes_per_vector, "metadata_bytes_per_vector", minimum=0))
    ram_rate = _num(ram_cost_per_gb_month_usd, "ram_cost_per_gb_month_usd", minimum=0.0)
    disk_rate = _num(disk_cost_per_gb_month_usd, "disk_cost_per_gb_month_usd", minimum=0.0)
    rep = int(_num(replicas, "replicas", minimum=1))

    raw_bytes = n_vec * dims * BYTES_PER_DIM[quant]
    if idx_type == "hnsw":
        # HNSW graph links overhead (~8 bytes per edge * 2 * M per node, plus level overhead).
        graph_bytes = n_vec * (m_param * 2.0 * 4.0 + 32.0) * 1.15
        ram_bytes = (raw_bytes + graph_bytes) * 1.15
    elif idx_type == "ivf":
        nlist = max(64, int(math.sqrt(n_vec)))
        graph_bytes = nlist * dims * 4.0 + n_vec * 8.0
        ram_bytes = (raw_bytes * 0.45 + graph_bytes) * 1.10
    else:
        graph_bytes = n_vec * 8.0
        ram_bytes = (raw_bytes + graph_bytes) * 1.05

    metadata_total_bytes = n_vec * meta_bytes
    disk_bytes = (raw_bytes + graph_bytes + metadata_total_bytes) * 1.2

    ram_gb_per_replica = ram_bytes / _GIB
    disk_gb_per_replica = disk_bytes / _GIB
    total_ram_gb = ram_gb_per_replica * rep
    total_disk_gb = disk_gb_per_replica * rep
    monthly_cost = total_ram_gb * ram_rate + total_disk_gb * disk_rate

    return {
        "plugin_id": PLUGIN_ID,
        "vector_count": n_vec,
        "dimensions": dims,
        "index_type": idx_type,
        "quantization": quant,
        "replicas": rep,
        "raw_vectors_gb": round(raw_bytes / _GIB, 3),
        "index_overhead_gb": round(graph_bytes / _GIB, 3),
        "metadata_gb": round(metadata_total_bytes / _GIB, 3),
        "ram_gb_per_replica": round(ram_gb_per_replica, 3),
        "disk_gb_per_replica": round(disk_gb_per_replica, 3),
        "total_ram_gb": round(total_ram_gb, 3),
        "total_disk_gb": round(total_disk_gb, 3),
        "monthly_ram_cost_usd": round(total_ram_gb * ram_rate, 2),
        "monthly_disk_cost_usd": round(total_disk_gb * disk_rate, 2),
        "monthly_hosting_cost_usd": round(monthly_cost, 2),
        "est_recall_retention": RECALL_RETENTION_EST[quant],
    }


def compare_quantization_options(
    vector_count: int,
    dimensions: int = 1536,
    index_type: str = "hnsw",
    quantizations: list[str] | None = None,
    ram_cost_per_gb_month_usd: float = 4.5,
    disk_cost_per_gb_month_usd: float = 0.12,
    replicas: int = 1,
) -> dict[str, Any]:
    """Compare storage footprints and costs across quantization formats."""
    formats = quantizations if quantizations else ["fp32", "fp16", "int8", "binary"]
    if not formats:
        raise ValueError("'quantizations' must be a non-empty list.")

    baseline = estimate_index_footprint(
        vector_count=vector_count,
        dimensions=dimensions,
        index_type=index_type,
        quantization="fp32",
        ram_cost_per_gb_month_usd=ram_cost_per_gb_month_usd,
        disk_cost_per_gb_month_usd=disk_cost_per_gb_month_usd,
        replicas=replicas,
    )
    base_ram = baseline["total_ram_gb"]
    base_cost = baseline["monthly_hosting_cost_usd"]

    rows: list[dict[str, Any]] = []
    for fmt in formats:
        fp = estimate_index_footprint(
            vector_count=vector_count,
            dimensions=dimensions,
            index_type=index_type,
            quantization=fmt,
            ram_cost_per_gb_month_usd=ram_cost_per_gb_month_usd,
            disk_cost_per_gb_month_usd=disk_cost_per_gb_month_usd,
            replicas=replicas,
        )
        ram_saved_pct = ((base_ram - fp["total_ram_gb"]) / base_ram * 100.0) if base_ram > 0 else 0.0
        cost_saved_pct = ((base_cost - fp["monthly_hosting_cost_usd"]) / base_cost * 100.0) if base_cost > 0 else 0.0
        rows.append(
            {
                "quantization": fmt.lower(),
                "total_ram_gb": fp["total_ram_gb"],
                "total_disk_gb": fp["total_disk_gb"],
                "monthly_hosting_cost_usd": fp["monthly_hosting_cost_usd"],
                "ram_savings_vs_fp32_pct": round(ram_saved_pct, 2),
                "cost_savings_vs_fp32_pct": round(cost_saved_pct, 2),
                "est_recall_retention": fp["est_recall_retention"],
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "vector_count": vector_count,
        "dimensions": dimensions,
        "index_type": index_type,
        "comparison": rows,
    }


def plan_rag_index_budget(
    total_corpus_tokens: float,
    dimensions: int = 1536,
    chunk_size_tokens: int = 512,
    chunk_overlap_tokens: int = 64,
    embed_cost_per_1m_tokens: float = 0.02,
    monthly_churn_ratio: float = 0.1,
    monthly_queries: float = 100_000.0,
    index_type: str = "hnsw",
    quantization: str = "int8",
    horizon_months: int = 12,
    replicas: int = 1,
) -> dict[str, Any]:
    """Produce a multi-month RAG embedding and vector index TCO plan."""
    months = int(_num(horizon_months, "horizon_months", minimum=1, maximum=36))
    embed = estimate_embedding_fees(
        total_corpus_tokens=total_corpus_tokens,
        chunk_size_tokens=chunk_size_tokens,
        chunk_overlap_tokens=chunk_overlap_tokens,
        embed_cost_per_1m_tokens=embed_cost_per_1m_tokens,
        monthly_churn_ratio=monthly_churn_ratio,
        monthly_queries=monthly_queries,
    )
    vec_count = max(1, embed["estimated_chunks"])
    footprint = estimate_index_footprint(
        vector_count=vec_count,
        dimensions=dimensions,
        index_type=index_type,
        quantization=quantization,
        replicas=replicas,
    )

    monthly_recurring = embed["monthly_recurring_embed_usd"] + footprint["monthly_hosting_cost_usd"]
    total_tco = embed["initial_ingest_cost_usd"] + monthly_recurring * months

    tips: list[str] = []
    if quantization.lower() == "fp32" and footprint["monthly_hosting_cost_usd"] > 20.0:
        tips.append("Consider INT8 scalar quantization to cut RAM footprint sharply with ~98.5% recall retention.")
    if embed["overlap_amplification_factor"] > 1.25:
        tips.append("Reduce chunk overlap below 15% of chunk size to lower ingestion and churn re-embedding fees.")
    if dimensions >= 1536 and vec_count >= 1_000_000:
        tips.append("Evaluate Matryoshka/truncated dimensions (e.g., 768 or 1024) to halve vector memory.")
    if not tips:
        tips.append("Index sizing and embedding budget appear balanced.")

    return {
        "plugin_id": PLUGIN_ID,
        "horizon_months": months,
        "embedding_summary": embed,
        "index_footprint": footprint,
        "monthly_total_recurring_usd": round(monthly_recurring, 2),
        "horizon_total_tco_usd": round(total_tco, 2),
        "optimization_tips": tips,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "estimate_embedding_fees":
        return estimate_embedding_fees(
            total_corpus_tokens=args.get("total_corpus_tokens", 0),
            chunk_size_tokens=int(args.get("chunk_size_tokens", 512)),
            chunk_overlap_tokens=int(args.get("chunk_overlap_tokens", 64)),
            embed_cost_per_1m_tokens=float(args.get("embed_cost_per_1m_tokens", 0.02)),
            monthly_churn_ratio=float(args.get("monthly_churn_ratio", 0.1)),
            monthly_queries=float(args.get("monthly_queries", 100_000.0)),
            avg_query_tokens=float(args.get("avg_query_tokens", 32.0)),
            batch_discount_rate=float(args.get("batch_discount_rate", 0.0)),
        )
    if name == "estimate_index_footprint":
        return estimate_index_footprint(
            vector_count=int(args.get("vector_count", 1)),
            dimensions=int(args.get("dimensions", 1536)),
            index_type=args.get("index_type", "hnsw"),
            quantization=args.get("quantization", "fp32"),
            hnsw_m=int(args.get("hnsw_m", 16)),
            metadata_bytes_per_vector=int(args.get("metadata_bytes_per_vector", 256)),
            ram_cost_per_gb_month_usd=float(args.get("ram_cost_per_gb_month_usd", 4.5)),
            disk_cost_per_gb_month_usd=float(args.get("disk_cost_per_gb_month_usd", 0.12)),
            replicas=int(args.get("replicas", 1)),
        )
    if name == "compare_quantization_options":
        return compare_quantization_options(
            vector_count=int(args.get("vector_count", 1)),
            dimensions=int(args.get("dimensions", 1536)),
            index_type=args.get("index_type", "hnsw"),
            quantizations=args.get("quantizations"),
            ram_cost_per_gb_month_usd=float(args.get("ram_cost_per_gb_month_usd", 4.5)),
            disk_cost_per_gb_month_usd=float(args.get("disk_cost_per_gb_month_usd", 0.12)),
            replicas=int(args.get("replicas", 1)),
        )
    if name == "plan_rag_index_budget":
        return plan_rag_index_budget(
            total_corpus_tokens=args.get("total_corpus_tokens", 0),
            dimensions=int(args.get("dimensions", 1536)),
            chunk_size_tokens=int(args.get("chunk_size_tokens", 512)),
            chunk_overlap_tokens=int(args.get("chunk_overlap_tokens", 64)),
            embed_cost_per_1m_tokens=float(args.get("embed_cost_per_1m_tokens", 0.02)),
            monthly_churn_ratio=float(args.get("monthly_churn_ratio", 0.1)),
            monthly_queries=float(args.get("monthly_queries", 100_000.0)),
            index_type=args.get("index_type", "hnsw"),
            quantization=args.get("quantization", "int8"),
            horizon_months=int(args.get("horizon_months", 12)),
            replicas=int(args.get("replicas", 1)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Vector Embedding & Index Storage Cost Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
