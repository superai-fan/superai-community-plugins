"""Pure-stdlib HyperLogLog cardinality and Count-Min Sketch heavy-hitter toolkit."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-hyperloglog-sketch"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "hll_estimate",
        "description": "Compute a HyperLogLog sketch, cardinality estimate, error bounds, and exact memory comparison.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "precision": {"type": "integer"},
                "include_registers": {"type": "boolean"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "hll_merge",
        "description": "Merge multiple HyperLogLog register lists into one union cardinality estimate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sketches": {"type": "array", "items": {"type": "array"}},
                "precision": {"type": "integer"},
            },
            "required": ["sketches"],
        },
    },
    {
        "name": "cms_heavy_hitters",
        "description": "Run a Count-Min Sketch over items and compare estimated vs exact counts for top keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "width": {"type": "integer"},
                "depth": {"type": "integer"},
                "top_k": {"type": "integer"},
                "include_matrix": {"type": "boolean"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "cms_merge",
        "description": "Merge multiple Count-Min Sketch matrices and query estimated counts for specified keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrices": {"type": "array", "items": {"type": "array"}},
                "query_keys": {"type": "array"},
            },
            "required": ["matrices"],
        },
    },
    {
        "name": "sketch_sizing",
        "description": "Calculate recommended HLL precision p and CMS (width, depth) for target error bounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_rel_error": {"type": "number"},
                "cms_epsilon": {"type": "number"},
                "cms_delta": {"type": "number"},
            },
        },
    },
]


def _alpha(m: int) -> float:
    if m == 16:
        return 0.673
    if m == 32:
        return 0.697
    if m == 64:
        return 0.709
    return 0.7213 / (1.0 + 1.079 / m)


def _hash64(value: str, seed: int = 0) -> int:
    digest = hashlib.blake2b(f"{seed}:{value}".encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, byteorder="big", signed=False)


def _rho(bits: int, max_bits: int) -> int:
    """Position of first 1-bit from MSB (1-indexed)."""
    if bits == 0:
        return max_bits + 1
    return (max_bits - bits.bit_length()) + 1


def _estimate_from_registers(registers: list[int], precision: int) -> dict[str, Any]:
    m = 1 << precision
    inv_sum = sum(2.0 ** (-r) for r in registers)
    raw = _alpha(m) * (m * m) / inv_sum
    zeros = registers.count(0)
    if raw <= 2.5 * m and zeros > 0:
        est = m * math.log(m / zeros)
        method = "linear_counting"
    else:
        est = raw
        method = "hll_harmonic"
    rel_err = 1.04 / math.sqrt(m)
    return {
        "precision": precision,
        "register_count": m,
        "register_bytes": m,
        "estimate": round(est, 2),
        "method": method,
        "std_relative_error": round(rel_err, 4),
        "ci95_low": max(0.0, round(est * (1.0 - 1.96 * rel_err), 2)),
        "ci95_high": round(est * (1.0 + 1.96 * rel_err), 2),
        "zero_registers": zeros,
    }


def hll_estimate(
    items: list[Any],
    precision: int = 10,
    include_registers: bool = False,
) -> dict[str, Any]:
    """Build a HyperLogLog sketch over items and compare against exact cardinality."""
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    if precision < 4 or precision > 14:
        raise ValueError("precision must be between 4 and 14")
    m = 1 << precision
    regs = [0] * m
    rem_bits = 64 - precision
    exact_set: set[str] = set()
    for item in items:
        s = str(item)
        exact_set.add(s)
        hv = _hash64(s, seed=0)
        idx = hv >> rem_bits
        tail = hv & ((1 << rem_bits) - 1)
        rank = _rho(tail, rem_bits)
        if rank > regs[idx]:
            regs[idx] = rank

    summary = _estimate_from_registers(regs, precision)
    exact_n = len(exact_set)
    exact_bytes = sum(len(s.encode("utf-8")) + 48 for s in exact_set)
    abs_err = abs(summary["estimate"] - exact_n)
    summary.update({
        "total_items": len(items),
        "exact_cardinality": exact_n,
        "abs_error": round(abs_err, 2),
        "relative_error": round((abs_err / exact_n) if exact_n else 0.0, 4),
        "estimated_exact_set_bytes": exact_bytes,
        "memory_ratio_exact_to_hll": round(exact_bytes / max(1, m), 2),
    })
    if include_registers:
        summary["registers"] = regs
    return summary


def hll_merge(sketches: list[list[int]], precision: int | None = None) -> dict[str, Any]:
    """Merge multiple HyperLogLog register arrays by elementwise maximum."""
    if not isinstance(sketches, list) or len(sketches) < 2:
        raise ValueError("sketches must contain at least two register lists")
    m = len(sketches[0])
    if m == 0 or (m & (m - 1)) != 0:
        raise ValueError("Register list length must be a power of 2")
    p = int(round(math.log2(m)))
    if precision is not None and precision != p:
        raise ValueError(f"precision {precision} does not match register length {m}")
    merged = [0] * m
    for idx, reg in enumerate(sketches):
        if not isinstance(reg, list) or len(reg) != m:
            raise ValueError(f"Sketch {idx} length does not match {m}")
        for i in range(m):
            v = int(reg[i])
            if v > merged[i]:
                merged[i] = v
    res = _estimate_from_registers(merged, p)
    res["merged_sketch_count"] = len(sketches)
    return res


def cms_heavy_hitters(
    items: list[Any],
    width: int = 128,
    depth: int = 4,
    top_k: int = 10,
    include_matrix: bool = False,
) -> dict[str, Any]:
    """Run a Count-Min Sketch over items and return top estimated vs exact counts."""
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    if width < 8 or width > 4096 or depth < 1 or depth > 12:
        raise ValueError("width must be in [8, 4096] and depth in [1, 12]")
    matrix = [[0] * width for _ in range(depth)]
    exact: Counter[str] = Counter()
    for item in items:
        s = str(item)
        exact[s] += 1
        for r in range(depth):
            col = _hash64(s, seed=r + 17) % width
            matrix[r][col] += 1

    def query_cms(key: str) -> int:
        return min(matrix[r][_hash64(key, seed=r + 17) % width] for r in range(depth))

    rows = []
    for key, exact_cnt in exact.most_common(max(1, int(top_k))):
        est = query_cms(key)
        rows.append({
            "key": key,
            "exact_count": exact_cnt,
            "estimated_count": est,
            "overestimate": est - exact_cnt,
        })
    epsilon = round(math.e / width, 5)
    delta = round(math.exp(-depth), 5)
    out: dict[str, Any] = {
        "width": width,
        "depth": depth,
        "sketch_bytes": width * depth * 4,
        "epsilon_bound": epsilon,
        "delta_bound": delta,
        "total_items": len(items),
        "unique_keys": len(exact),
        "max_error_bound": round(epsilon * len(items), 2),
        "top_items": rows,
    }
    if include_matrix:
        out["matrix"] = matrix
    return out


def cms_merge(matrices: list[list[list[int]]], query_keys: list[Any] | None = None) -> dict[str, Any]:
    """Merge multiple Count-Min Sketch matrices by elementwise sum."""
    if not isinstance(matrices, list) or len(matrices) < 2:
        raise ValueError("matrices must contain at least two CMS matrices")
    depth = len(matrices[0])
    width = len(matrices[0][0]) if depth > 0 else 0
    if depth == 0 or width == 0:
        raise ValueError("CMS matrix dimensions must be positive")
    merged = [[0] * width for _ in range(depth)]
    for idx, mat in enumerate(matrices):
        if len(mat) != depth or any(len(row) != width for row in mat):
            raise ValueError(f"Matrix {idx} dimensions do not match ({depth}x{width})")
        for r in range(depth):
            for c in range(width):
                merged[r][c] += int(mat[r][c])

    results = {}
    for k in (query_keys or []):
        s = str(k)
        results[s] = min(merged[r][_hash64(s, seed=r + 17) % width] for r in range(depth))
    return {
        "merged_count": len(matrices),
        "depth": depth,
        "width": width,
        "total_stream_estimate": sum(merged[0]),
        "queries": results,
    }


def sketch_sizing(
    target_rel_error: float = 0.03,
    cms_epsilon: float = 0.01,
    cms_delta: float = 0.01,
) -> dict[str, Any]:
    """Recommend HLL precision and CMS dimensions for target error guarantees."""
    if not (0.005 <= target_rel_error <= 0.5):
        raise ValueError("target_rel_error must be within [0.005, 0.5]")
    if not (0.0001 <= cms_epsilon <= 0.5) or not (0.0001 <= cms_delta <= 0.5):
        raise ValueError("cms_epsilon and cms_delta must be within [0.0001, 0.5]")
    needed_m = (1.04 / target_rel_error) ** 2
    precision = max(4, min(18, math.ceil(math.log2(needed_m))))
    hll_m = 1 << precision
    width = math.ceil(math.e / cms_epsilon)
    depth = math.ceil(math.log(1.0 / cms_delta))
    return {
        "hll": {
            "precision": precision,
            "registers": hll_m,
            "bytes": hll_m,
            "actual_std_rel_error": round(1.04 / math.sqrt(hll_m), 4),
        },
        "cms": {
            "width": width,
            "depth": depth,
            "bytes_int32": width * depth * 4,
            "actual_epsilon": round(math.e / width, 5),
            "actual_delta": round(math.exp(-depth), 5),
        },
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "hll_estimate":
            result = hll_estimate(
                args["items"],
                precision=int(args.get("precision", 10)),
                include_registers=bool(args.get("include_registers", False)),
            )
        elif tool_name == "hll_merge":
            result = hll_merge(args["sketches"], precision=args.get("precision"))
        elif tool_name == "cms_heavy_hitters":
            result = cms_heavy_hitters(
                args["items"],
                width=int(args.get("width", 128)),
                depth=int(args.get("depth", 4)),
                top_k=int(args.get("top_k", 10)),
                include_matrix=bool(args.get("include_matrix", False)),
            )
        elif tool_name == "cms_merge":
            result = cms_merge(args["matrices"], query_keys=args.get("query_keys"))
        elif tool_name == "sketch_sizing":
            result = sketch_sizing(
                target_rel_error=float(args.get("target_rel_error", 0.03)),
                cms_epsilon=float(args.get("cms_epsilon", 0.01)),
                cms_delta=float(args.get("cms_delta", 0.01)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="HyperLogLog and Count-Min Sketch toolkit")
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
