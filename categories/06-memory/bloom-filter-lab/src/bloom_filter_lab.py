"""Pure-stdlib Bloom and Counting-Bloom filter toolkit."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-bloom-filter-lab"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "size_filter",
        "description": "Compute optimal bit-array size m, hash count k, and byte footprint for a target FP rate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expected_items": {"type": "integer"},
                "target_fp_rate": {"type": "number"},
            },
            "required": ["expected_items", "target_fp_rate"],
        },
    },
    {
        "name": "bloom_query",
        "description": "Insert items into a Bloom filter and evaluate membership queries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "insert": {"type": "array"},
                "queries": {"type": "array"},
                "bits": {"type": "integer"},
                "hashes": {"type": "integer"},
                "target_fp_rate": {"type": "number"},
            },
            "required": ["insert", "queries"],
        },
    },
    {
        "name": "counting_bloom_ops",
        "description": "Execute insert, delete, and query operations on a Counting-Bloom filter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operations": {"type": "array", "items": {"type": "object"}},
                "buckets": {"type": "integer"},
                "hashes": {"type": "integer"},
                "counter_bits": {"type": "integer"},
            },
            "required": ["operations"],
        },
    },
    {
        "name": "measure_fp_rate",
        "description": "Measure empirical vs theoretical false-positive rate using negative probe items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "insert": {"type": "array"},
                "negatives": {"type": "array"},
                "bits": {"type": "integer"},
                "hashes": {"type": "integer"},
            },
            "required": ["insert", "negatives"],
        },
    },
    {
        "name": "capacity_headroom",
        "description": "Estimate current cardinality, FP rate, and remaining headroom from bit-array fill ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bits": {"type": "integer"},
                "hashes": {"type": "integer"},
                "set_bits": {"type": "integer"},
                "target_fp_rate": {"type": "number"},
            },
            "required": ["bits", "hashes", "set_bits"],
        },
    },
]


def _positions(item: str, size: int, k: int) -> list[int]:
    """Compute k positions via double hashing using BLAKE2b."""
    raw = str(item).encode("utf-8")
    d1 = hashlib.blake2b(b"h1:" + raw, digest_size=8).digest()
    d2 = hashlib.blake2b(b"h2:" + raw, digest_size=8).digest()
    h1 = int.from_bytes(d1, "big")
    h2 = int.from_bytes(d2, "big") | 1
    return [(h1 + i * h2) % size for i in range(k)]


def _optimal_params(n: int, p: float) -> tuple[int, int]:
    """Return optimal (m_bits, k_hashes) for expected_items n and target FP rate p."""
    if n < 1:
        raise ValueError("expected_items must be positive")
    if not (0.0 < p < 1.0):
        raise ValueError("target_fp_rate must be strictly between 0 and 1")
    ln2 = math.log(2.0)
    m = max(8, math.ceil(-(n * math.log(p)) / (ln2 * ln2)))
    k = max(1, round((m / n) * ln2))
    return m, k


def _theoretical_fp(m: int, k: int, n: int) -> float:
    """Compute theoretical false-positive probability after inserting n items."""
    if m <= 0 or n <= 0:
        return 0.0
    return (1.0 - math.exp(-k * n / m)) ** k


def size_filter(expected_items: int, target_fp_rate: float) -> dict[str, Any]:
    """Calculate optimal Bloom filter parameters and byte footprint."""
    m, k = _optimal_params(int(expected_items), float(target_fp_rate))
    achieved_fp = _theoretical_fp(m, k, int(expected_items))
    return {
        "expected_items": int(expected_items),
        "target_fp_rate": float(target_fp_rate),
        "optimal_bits": m,
        "optimal_bytes": math.ceil(m / 8),
        "counting_bytes_4bit": math.ceil(m / 2),
        "optimal_hashes": k,
        "bits_per_item": round(m / int(expected_items), 2),
        "expected_fp_at_capacity": round(achieved_fp, 6),
    }


def bloom_query(
    insert: list[Any],
    queries: list[Any],
    bits: int | None = None,
    hashes: int | None = None,
    target_fp_rate: float = 0.01,
) -> dict[str, Any]:
    """Build a Bloom filter from insert items and evaluate membership queries."""
    if not isinstance(insert, list) or not isinstance(queries, list):
        raise ValueError("insert and queries must be lists")
    opt_m, opt_k = _optimal_params(max(1, len(insert)), target_fp_rate)
    m = int(bits) if bits is not None else opt_m
    k = int(hashes) if hashes is not None else opt_k
    if m < 8 or k < 1:
        raise ValueError("bits must be >= 8 and hashes >= 1")

    bitset = 0
    for item in insert:
        for pos in _positions(str(item), m, k):
            bitset |= (1 << pos)

    set_bits = bitset.bit_count()
    results = []
    for q in queries:
        present = all((bitset >> pos) & 1 for pos in _positions(str(q), m, k))
        results.append({"item": str(q), "probably_present": present})

    return {
        "bits": m,
        "bytes": math.ceil(m / 8),
        "hashes": k,
        "inserted_count": len(insert),
        "set_bits": set_bits,
        "fill_ratio": round(set_bits / m, 4),
        "theoretical_fp_rate": round(_theoretical_fp(m, k, len(insert)), 6),
        "results": results,
    }


def counting_bloom_ops(
    operations: list[dict[str, Any]],
    buckets: int = 128,
    hashes: int = 4,
    counter_bits: int = 4,
) -> dict[str, Any]:
    """Execute insert, delete, and query operations on a Counting-Bloom filter."""
    if not isinstance(operations, list):
        raise ValueError("operations must be a list")
    if buckets < 8 or hashes < 1 or counter_bits not in (4, 8, 16):
        raise ValueError("buckets >= 8, hashes >= 1, and counter_bits in {4, 8, 16}")
    max_val = (1 << counter_bits) - 1
    counters = [0] * buckets
    overflows = 0
    underflows = 0
    query_results = []
    active_inserts = 0

    for idx, op in enumerate(operations):
        if not isinstance(op, dict):
            raise ValueError(f"Operation {idx} must be an object")
        kind = str(op.get("op", "")).lower()
        item = str(op.get("item", ""))
        positions = _positions(item, buckets, hashes)
        if kind == "insert":
            for pos in positions:
                if counters[pos] >= max_val:
                    overflows += 1
                else:
                    counters[pos] += 1
            active_inserts += 1
        elif kind == "delete":
            if all(counters[pos] > 0 for pos in positions):
                for pos in positions:
                    counters[pos] -= 1
                active_inserts = max(0, active_inserts - 1)
            else:
                underflows += 1
        elif kind == "query":
            present = all(counters[pos] > 0 for pos in positions)
            query_results.append({"item": item, "probably_present": present})
        else:
            raise ValueError(f"Unsupported operation {kind!r}; expected insert/delete/query")

    nonzero = sum(1 for c in counters if c > 0)
    return {
        "buckets": buckets,
        "hashes": hashes,
        "counter_bits": counter_bits,
        "bytes": math.ceil((buckets * counter_bits) / 8),
        "nonzero_buckets": nonzero,
        "fill_ratio": round(nonzero / buckets, 4),
        "max_counter": max(counters),
        "overflows": overflows,
        "underflows": underflows,
        "net_inserts": active_inserts,
        "query_results": query_results,
    }


def measure_fp_rate(
    insert: list[Any],
    negatives: list[Any],
    bits: int = 256,
    hashes: int = 4,
) -> dict[str, Any]:
    """Measure empirical false-positive rate against theoretical expectation."""
    if not isinstance(insert, list) or not isinstance(negatives, list) or not negatives:
        raise ValueError("insert must be a list and negatives must be a non-empty list")
    inserted_set = {str(x) for x in insert}
    clean_negs = [str(x) for x in negatives if str(x) not in inserted_set]
    if not clean_negs:
        raise ValueError("negatives must contain at least one item not in insert")
    out = bloom_query(insert, clean_negs, bits=bits, hashes=hashes)
    fps = sum(1 for r in out["results"] if r["probably_present"])
    emp_fp = fps / len(clean_negs)
    return {
        "bits": bits,
        "hashes": hashes,
        "inserted_unique": len(inserted_set),
        "negative_probes": len(clean_negs),
        "false_positives": fps,
        "empirical_fp_rate": round(emp_fp, 6),
        "theoretical_fp_rate": out["theoretical_fp_rate"],
        "fill_ratio": out["fill_ratio"],
    }


def capacity_headroom(
    bits: int,
    hashes: int,
    set_bits: int,
    target_fp_rate: float = 0.01,
) -> dict[str, Any]:
    """Estimate inserted cardinality and safe remaining capacity from bit fill ratio."""
    if bits < 8 or hashes < 1:
        raise ValueError("bits must be >= 8 and hashes >= 1")
    if set_bits < 0 or set_bits > bits:
        raise ValueError("set_bits must be within [0, bits]")
    if not (0.0 < target_fp_rate < 1.0):
        raise ValueError("target_fp_rate must be strictly between 0 and 1")
    fill = set_bits / bits
    if fill >= 1.0:
        est_n = float("inf")
        cur_fp = 1.0
    elif fill == 0.0:
        est_n = 0.0
        cur_fp = 0.0
    else:
        est_n = -(bits / hashes) * math.log(1.0 - fill)
        cur_fp = fill ** hashes

    # Max n staying under target_fp_rate for given (bits, hashes):
    max_fill = target_fp_rate ** (1.0 / hashes)
    max_n = -(bits / hashes) * math.log(1.0 - min(0.999999, max_fill))
    remaining = max(0.0, max_n - est_n) if math.isfinite(est_n) else 0.0
    return {
        "bits": bits,
        "hashes": hashes,
        "set_bits": set_bits,
        "fill_ratio": round(fill, 4),
        "estimated_items": round(est_n, 1) if math.isfinite(est_n) else None,
        "estimated_fp_rate": round(cur_fp, 6),
        "max_items_at_target_fp": round(max_n, 1),
        "remaining_headroom": round(remaining, 1),
        "within_target_fp": cur_fp <= target_fp_rate,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "size_filter":
            result = size_filter(int(args["expected_items"]), float(args["target_fp_rate"]))
        elif tool_name == "bloom_query":
            result = bloom_query(
                args["insert"],
                args["queries"],
                bits=int(args["bits"]) if args.get("bits") is not None else None,
                hashes=int(args["hashes"]) if args.get("hashes") is not None else None,
                target_fp_rate=float(args.get("target_fp_rate", 0.01)),
            )
        elif tool_name == "counting_bloom_ops":
            result = counting_bloom_ops(
                args["operations"],
                buckets=int(args.get("buckets", 128)),
                hashes=int(args.get("hashes", 4)),
                counter_bits=int(args.get("counter_bits", 4)),
            )
        elif tool_name == "measure_fp_rate":
            result = measure_fp_rate(
                args["insert"],
                args["negatives"],
                bits=int(args.get("bits", 256)),
                hashes=int(args.get("hashes", 4)),
            )
        elif tool_name == "capacity_headroom":
            result = capacity_headroom(
                int(args["bits"]),
                int(args["hashes"]),
                int(args["set_bits"]),
                target_fp_rate=float(args.get("target_fp_rate", 0.01)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bloom and Counting-Bloom filter lab")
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
