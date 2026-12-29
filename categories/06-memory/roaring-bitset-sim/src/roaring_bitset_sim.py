"""Pure-Python Roaring-inspired compressed bitmap engine."""

from __future__ import annotations

import argparse
import bisect
import json
import math
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-roaring-bitset-sim"

_MAX_UINT32 = 0xFFFFFFFF
_BITMAP_BYTES = 8192  # 65536 bits / 8

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_roaring",
        "description": "Build a Roaring-style compressed bitmap with array, bitmap, and run containers.",
        "parameters": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "enable_run_optimize": {"type": "boolean", "default": True},
            },
            "required": ["values"],
        },
    },
    {
        "name": "set_algebra",
        "description": "Execute AND, OR, XOR, or ANDNOT over named integer bitmaps.",
        "parameters": {
            "type": "object",
            "properties": {
                "bitmaps": {"type": "object"},
                "names": {"type": "array"},
                "op": {"type": "string", "default": "and"},
                "include_values": {"type": "boolean", "default": True},
                "max_values": {"type": "integer", "default": 200},
            },
            "required": ["bitmaps", "names"],
        },
    },
    {
        "name": "rank_select",
        "description": "Answer contains(x), rank(x), and select(k) queries on a compressed Roaring bitmap.",
        "parameters": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "contains": {"type": "array", "default": []},
                "rank": {"type": "array", "default": []},
                "select": {"type": "array", "default": []},
            },
            "required": ["values"],
        },
    },
    {
        "name": "run_optimize",
        "description": "Measure memory savings achieved by converting eligible chunks to run containers.",
        "parameters": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "benchmark_memory",
        "description": "Compare Roaring bitmap memory against sorted uint32 array, dense bitset, and hash set.",
        "parameters": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
            },
            "required": ["values"],
        },
    },
]


def _normalize_uint32_list(raw: Any) -> list[int]:
    if not isinstance(raw, list):
        raise ValueError("values must be a list of non-negative 32-bit integers")
    vals: set[int] = set()
    for v in raw:
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError("all bitmap entries must be integers")
        if v < 0 or v > _MAX_UINT32:
            raise ValueError(f"value {v} out of uint32 range [0, {_MAX_UINT32}]")
        vals.add(v)
    return sorted(vals)


def _compute_runs(sorted_lows: list[int]) -> list[tuple[int, int]]:
    if not sorted_lows:
        return []
    runs: list[tuple[int, int]] = []
    start = prev = sorted_lows[0]
    for x in sorted_lows[1:]:
        if x == prev + 1:
            prev = x
        else:
            runs.append((start, prev - start + 1))
            start = prev = x
    runs.append((start, prev - start + 1))
    return runs


def _choose_container(sorted_lows: list[int], enable_run: bool) -> dict[str, Any]:
    card = len(sorted_lows)
    array_bytes = card * 2
    bitmap_bytes = _BITMAP_BYTES
    runs = _compute_runs(sorted_lows) if enable_run else []
    run_bytes = (len(runs) * 4 + 2) if enable_run else (1 << 30)

    if enable_run and run_bytes <= min(array_bytes, bitmap_bytes):
        return {"type": "run", "cardinality": card, "bytes": run_bytes, "runs": runs, "values": sorted_lows}
    if array_bytes <= bitmap_bytes:
        return {"type": "array", "cardinality": card, "bytes": array_bytes, "values": sorted_lows}
    return {"type": "bitmap", "cardinality": card, "bytes": bitmap_bytes, "values": sorted_lows}


class _RoaringBitmap:
    """Roaring-style chunked bitmap with array, bitmap, and run container accounting."""

    def __init__(self, values: list[int], enable_run: bool = True) -> None:
        self.enable_run = enable_run
        self.sorted_values = sorted(set(values))
        chunks: dict[int, list[int]] = defaultdict(list)
        for v in self.sorted_values:
            chunks[v >> 16].append(v & 0xFFFF)
        self.containers: dict[int, dict[str, Any]] = {}
        for high_key in sorted(chunks.keys()):
            self.containers[high_key] = _choose_container(chunks[high_key], enable_run)

    @property
    def cardinality(self) -> int:
        return len(self.sorted_values)

    def total_bytes(self) -> int:
        # 4-byte header per key (2-byte key + 2-byte card-1) + container payload bytes.
        return sum(4 + c["bytes"] for c in self.containers.values())

    def contains(self, x: int) -> bool:
        hi, lo = x >> 16, x & 0xFFFF
        cont = self.containers.get(hi)
        if cont is None:
            return False
        vals = cont["values"]
        pos = bisect.bisect_left(vals, lo)
        return pos < len(vals) and vals[pos] == lo

    def rank(self, x: int) -> int:
        if x < 0:
            return 0
        hi, lo = x >> 16, x & 0xFFFF
        total = 0
        for key, cont in self.containers.items():
            if key < hi:
                total += cont["cardinality"]
            elif key == hi:
                total += bisect.bisect_right(cont["values"], lo)
                break
            else:
                break
        return total

    def select(self, k: int) -> int | None:
        if k < 0 or k >= self.cardinality:
            return None
        rem = k
        for key, cont in self.containers.items():
            if rem < cont["cardinality"]:
                return (key << 16) | cont["values"][rem]
            rem -= cont["cardinality"]
        return None

    def summary(self) -> dict[str, Any]:
        type_counts = Counter(c["type"] for c in self.containers.values())
        container_rows = []
        for key, cont in self.containers.items():
            row: dict[str, Any] = {
                "high_key": key,
                "type": cont["type"],
                "cardinality": cont["cardinality"],
                "bytes": cont["bytes"],
            }
            if cont["type"] == "run":
                row["run_count"] = len(cont["runs"])
            container_rows.append(row)
        total_b = self.total_bytes()
        raw_u32_b = self.cardinality * 4
        ratio = round(raw_u32_b / float(max(1, total_b)), 4) if self.cardinality else 0.0
        return {
            "cardinality": self.cardinality,
            "container_count": len(self.containers),
            "container_types": {
                "array": type_counts["array"],
                "bitmap": type_counts["bitmap"],
                "run": type_counts["run"],
            },
            "roaring_bytes": total_b,
            "uint32_array_bytes": raw_u32_b,
            "compression_ratio_vs_uint32": ratio,
            "containers": container_rows,
        }


def _tool_build_roaring(args: dict[str, Any]) -> dict[str, Any]:
    vals = _normalize_uint32_list(args.get("values"))
    enable_run = bool(args.get("enable_run_optimize", True))
    return _RoaringBitmap(vals, enable_run=enable_run).summary()


def _tool_set_algebra(args: dict[str, Any]) -> dict[str, Any]:
    bitmaps_raw = args.get("bitmaps")
    names_raw = args.get("names")
    if not isinstance(bitmaps_raw, dict) or not isinstance(names_raw, list) or not names_raw:
        raise ValueError("bitmaps (dict) and non-empty names (list) are required")
    op = str(args.get("op", "and")).lower()
    if op not in ("and", "or", "xor", "andnot"):
        raise ValueError("op must be 'and', 'or', 'xor', or 'andnot'")
    include_vals = bool(args.get("include_values", True))
    max_vals = max(1, int(args.get("max_values", 200)))

    sets: list[set[int]] = []
    for name in names_raw:
        if name not in bitmaps_raw:
            raise ValueError(f"unknown bitmap name: {name}")
        sets.append(set(_normalize_uint32_list(bitmaps_raw[name])))

    acc = set(sets[0])
    for nxt in sets[1:]:
        if op == "and":
            acc &= nxt
        elif op == "or":
            acc |= nxt
        elif op == "xor":
            acc ^= nxt
        else:
            acc -= nxt

    rb = _RoaringBitmap(sorted(acc), enable_run=True)
    res = rb.summary()
    res["op"] = op
    res["operand_names"] = [str(n) for n in names_raw]
    if include_vals:
        res["values"] = rb.sorted_values[:max_vals]
        res["truncated"] = len(rb.sorted_values) > max_vals
    return res


def _tool_rank_select(args: dict[str, Any]) -> dict[str, Any]:
    vals = _normalize_uint32_list(args.get("values"))
    rb = _RoaringBitmap(vals, enable_run=True)
    contains_q = [int(x) for x in args.get("contains", [])]
    rank_q = [int(x) for x in args.get("rank", [])]
    select_q = [int(x) for x in args.get("select", [])]
    return {
        "cardinality": rb.cardinality,
        "contains": {str(x): rb.contains(x) for x in contains_q},
        "rank": {str(x): rb.rank(x) for x in rank_q},
        "select": {str(k): rb.select(k) for k in select_q},
    }


def _tool_run_optimize(args: dict[str, Any]) -> dict[str, Any]:
    vals = _normalize_uint32_list(args.get("values"))
    before = _RoaringBitmap(vals, enable_run=False)
    after = _RoaringBitmap(vals, enable_run=True)
    b_bytes = before.total_bytes()
    a_bytes = after.total_bytes()
    saved = b_bytes - a_bytes
    pct = round((saved / float(max(1, b_bytes))) * 100.0, 2) if b_bytes else 0.0
    return {
        "cardinality": after.cardinality,
        "bytes_before": b_bytes,
        "bytes_after": a_bytes,
        "bytes_saved": saved,
        "savings_pct": pct,
        "types_before": before.summary()["container_types"],
        "types_after": after.summary()["container_types"],
    }


def _tool_benchmark_memory(args: dict[str, Any]) -> dict[str, Any]:
    vals = _normalize_uint32_list(args.get("values"))
    rb = _RoaringBitmap(vals, enable_run=True)
    roaring_b = rb.total_bytes()
    u32_b = len(vals) * 4
    span = (vals[-1] - vals[0] + 1) if vals else 0
    dense_b = math.ceil(span / 8.0) if span else 0
    # Rough Python set estimate (~32 bytes/entry overhead + int object size).
    py_set_est_b = len(vals) * 60
    candidates = {
        "roaring": roaring_b,
        "sorted_uint32": u32_b,
        "dense_bitset": dense_b,
        "python_set_est": py_set_est_b,
    }
    smallest = min(candidates.items(), key=lambda kv: kv[1])[0] if vals else "roaring"
    return {
        "cardinality": len(vals),
        "value_span": span,
        "bytes": candidates,
        "bits_per_element": round((roaring_b * 8.0) / float(len(vals)), 3) if vals else 0.0,
        "most_compact": smallest,
        "container_types": rb.summary()["container_types"],
    }


_HANDLERS = {
    "build_roaring": _tool_build_roaring,
    "set_algebra": _tool_set_algebra,
    "rank_select": _tool_rank_select,
    "run_optimize": _tool_run_optimize,
    "benchmark_memory": _tool_benchmark_memory,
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
    parser = argparse.ArgumentParser(description="Roaring Compressed Bitmap Engine CLI")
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
