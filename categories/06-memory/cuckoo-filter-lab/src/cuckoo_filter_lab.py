"""Pure-Python Cuckoo-filter-lite probabilistic set and Bloom comparator."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-cuckoo-filter-lab"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_ops",
        "description": "Execute insert, lookup, and delete sequences on a Cuckoo filter with kick-out stats.",
        "parameters": {
            "type": "object",
            "properties": {
                "inserts": {"type": "array", "default": []},
                "lookups": {"type": "array", "default": []},
                "deletes": {"type": "array", "default": []},
                "num_buckets": {"type": "integer", "default": 64},
                "bucket_size": {"type": "integer", "default": 4},
                "fingerprint_bits": {"type": "integer", "default": 12},
                "max_kicks": {"type": "integer", "default": 500},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "measure_false_positives",
        "description": "Measure empirical false-positive rate and false-negative rate against theoretical bounds.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "negative_items": {"type": "array"},
                "num_buckets": {"type": "integer", "default": 64},
                "bucket_size": {"type": "integer", "default": 4},
                "fingerprint_bits": {"type": "integer", "default": 8},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items", "negative_items"],
        },
    },
    {
        "name": "compare_with_bloom",
        "description": "Compare Cuckoo filter vs an equal-memory Bloom filter on bits/item and theoretical FP.",
        "parameters": {
            "type": "object",
            "properties": {
                "expected_items": {"type": "integer"},
                "target_fp_rate": {"type": "number", "default": 0.01},
                "bucket_size": {"type": "integer", "default": 4},
            },
            "required": ["expected_items"],
        },
    },
    {
        "name": "stress_load_factor",
        "description": "Insert synthetic items until failure to measure achievable load factor and kick-outs.",
        "parameters": {
            "type": "object",
            "properties": {
                "num_buckets": {"type": "integer", "default": 64},
                "bucket_size": {"type": "integer", "default": 4},
                "fingerprint_bits": {"type": "integer", "default": 12},
                "max_kicks": {"type": "integer", "default": 500},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "size_filter",
        "description": "Calculate recommended power-of-two bucket count, fingerprint bits, and memory footprint.",
        "parameters": {
            "type": "object",
            "properties": {
                "expected_items": {"type": "integer"},
                "target_fp_rate": {"type": "number", "default": 0.01},
                "bucket_size": {"type": "integer", "default": 4},
                "target_load_factor": {"type": "number", "default": 0.9},
            },
            "required": ["expected_items"],
        },
    },
]


def _next_pow2(n: int) -> int:
    if n <= 1:
        return 1
    return 1 << (n - 1).bit_length()


def _stable_hash(data: str, salt: str = "cf") -> int:
    digest = hashlib.sha256(f"{salt}:{data}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


class _CuckooFilter:
    """Partial-key Cuckoo filter using power-of-two buckets."""

    def __init__(
        self,
        num_buckets: int = 64,
        bucket_size: int = 4,
        fingerprint_bits: int = 12,
        max_kicks: int = 500,
        seed: int = 42,
    ) -> None:
        if num_buckets < 2:
            raise ValueError("num_buckets must be >= 2")
        if bucket_size < 1:
            raise ValueError("bucket_size must be >= 1")
        if not (4 <= fingerprint_bits <= 32):
            raise ValueError("fingerprint_bits must be between 4 and 32")
        self.num_buckets = _next_pow2(num_buckets)
        self.bucket_size = bucket_size
        self.fp_bits = fingerprint_bits
        self.fp_mask = (1 << fingerprint_bits) - 1
        self.max_kicks = max(1, max_kicks)
        self.rng = random.Random(seed)
        self.buckets: list[list[int]] = [[] for _ in range(self.num_buckets)]
        self.count = 0
        self.total_kicks = 0
        self.max_kicks_seen = 0
        self.failed_inserts = 0

    def _fingerprint(self, item: str) -> int:
        fp = _stable_hash(item, "fp") & self.fp_mask
        return fp if fp != 0 else 1

    def _index_pair(self, item: str, fp: int) -> tuple[int, int]:
        i1 = _stable_hash(item, "idx") & (self.num_buckets - 1)
        alt_h = _stable_hash(str(fp), "alt") & (self.num_buckets - 1)
        i2 = (i1 ^ alt_h) & (self.num_buckets - 1)
        return i1, i2

    def insert(self, item: str) -> tuple[bool, int]:
        fp = self._fingerprint(item)
        i1, i2 = self._index_pair(item, fp)
        for idx in (i1, i2):
            if len(self.buckets[idx]) < self.bucket_size:
                self.buckets[idx].append(fp)
                self.count += 1
                return True, 0

        cur_idx = self.rng.choice((i1, i2))
        cur_fp = fp
        for kick in range(1, self.max_kicks + 1):
            slot = self.rng.randrange(self.bucket_size)
            evicted = self.buckets[cur_idx][slot]
            self.buckets[cur_idx][slot] = cur_fp
            cur_fp = evicted
            cur_idx = (cur_idx ^ (_stable_hash(str(cur_fp), "alt") & (self.num_buckets - 1))) & (self.num_buckets - 1)
            self.total_kicks += 1
            if kick > self.max_kicks_seen:
                self.max_kicks_seen = kick
            if len(self.buckets[cur_idx]) < self.bucket_size:
                self.buckets[cur_idx].append(cur_fp)
                self.count += 1
                return True, kick
        self.failed_inserts += 1
        return False, self.max_kicks

    def lookup(self, item: str) -> bool:
        fp = self._fingerprint(item)
        i1, i2 = self._index_pair(item, fp)
        return fp in self.buckets[i1] or fp in self.buckets[i2]

    def delete(self, item: str) -> bool:
        fp = self._fingerprint(item)
        i1, i2 = self._index_pair(item, fp)
        for idx in (i1, i2):
            bucket = self.buckets[idx]
            if fp in bucket:
                bucket.remove(fp)
                self.count -= 1
                return True
        return False

    def capacity(self) -> int:
        return self.num_buckets * self.bucket_size

    def load_factor(self) -> float:
        return round(self.count / float(self.capacity()), 4)

    def theoretical_fp_bound(self) -> float:
        return round(min(1.0, (2.0 * self.bucket_size) / float(1 << self.fp_bits)), 6)


def _sizing_math(expected_items: int, target_fp_rate: float, bucket_size: int, target_load_factor: float) -> dict[str, Any]:
    if expected_items <= 0:
        raise ValueError("expected_items must be positive")
    if not (0.0 < target_fp_rate < 1.0):
        raise ValueError("target_fp_rate must be in (0, 1)")
    if bucket_size < 1:
        raise ValueError("bucket_size must be >= 1")
    if not (0.1 <= target_load_factor <= 0.98):
        raise ValueError("target_load_factor must be in [0.1, 0.98]")

    fp_bits = max(4, math.ceil(math.log2((2.0 * bucket_size) / target_fp_rate)))
    min_buckets = math.ceil(expected_items / (bucket_size * target_load_factor))
    num_buckets = _next_pow2(max(2, min_buckets))
    total_slots = num_buckets * bucket_size
    total_bits = total_slots * fp_bits
    bits_per_item = round(total_bits / float(expected_items), 3)
    return {
        "expected_items": expected_items,
        "target_fp_rate": target_fp_rate,
        "num_buckets": num_buckets,
        "bucket_size": bucket_size,
        "fingerprint_bits": fp_bits,
        "total_slots": total_slots,
        "memory_bits": total_bits,
        "memory_bytes": math.ceil(total_bits / 8.0),
        "bits_per_item": bits_per_item,
        "theoretical_fp_upper_bound": round(min(1.0, (2.0 * bucket_size) / float(1 << fp_bits)), 6),
    }


def _tool_simulate_ops(args: dict[str, Any]) -> dict[str, Any]:
    cf = _CuckooFilter(
        num_buckets=int(args.get("num_buckets", 64)),
        bucket_size=int(args.get("bucket_size", 4)),
        fingerprint_bits=int(args.get("fingerprint_bits", 12)),
        max_kicks=int(args.get("max_kicks", 500)),
        seed=int(args.get("seed", 42)),
    )
    inserts = [str(x) for x in args.get("inserts", [])]
    lookups = [str(x) for x in args.get("lookups", [])]
    deletes = [str(x) for x in args.get("deletes", [])]

    inserted_ok = 0
    for item in inserts:
        ok, _ = cf.insert(item)
        if ok:
            inserted_ok += 1
    lookup_results = {item: cf.lookup(item) for item in lookups}
    delete_results = {item: cf.delete(item) for item in deletes}
    return {
        "num_buckets": cf.num_buckets,
        "bucket_size": cf.bucket_size,
        "fingerprint_bits": cf.fp_bits,
        "capacity": cf.capacity(),
        "items_stored": cf.count,
        "load_factor": cf.load_factor(),
        "inserted_ok": inserted_ok,
        "failed_inserts": cf.failed_inserts,
        "total_kicks": cf.total_kicks,
        "max_kicks_seen": cf.max_kicks_seen,
        "lookup_hits": sum(1 for v in lookup_results.values() if v),
        "delete_hits": sum(1 for v in delete_results.values() if v),
        "lookup_results": lookup_results,
        "delete_results": delete_results,
    }


def _tool_measure_false_positives(args: dict[str, Any]) -> dict[str, Any]:
    items = [str(x) for x in args.get("items", [])]
    neg_items = [str(x) for x in args.get("negative_items", [])]
    if not items or not neg_items:
        raise ValueError("items and negative_items must be non-empty lists")

    cf = _CuckooFilter(
        num_buckets=int(args.get("num_buckets", 64)),
        bucket_size=int(args.get("bucket_size", 4)),
        fingerprint_bits=int(args.get("fingerprint_bits", 8)),
        seed=int(args.get("seed", 42)),
    )
    inserted: list[str] = []
    for it in items:
        ok, _ = cf.insert(it)
        if ok:
            inserted.append(it)
    false_negatives = sum(1 for it in inserted if not cf.lookup(it))
    item_set = set(inserted)
    disjoint_neg = [x for x in neg_items if x not in item_set]
    false_positives = sum(1 for x in disjoint_neg if cf.lookup(x))
    emp_fpr = round(false_positives / float(len(disjoint_neg)), 6) if disjoint_neg else 0.0
    return {
        "inserted_count": len(inserted),
        "failed_inserts": cf.failed_inserts,
        "load_factor": cf.load_factor(),
        "false_negatives": false_negatives,
        "negative_probes": len(disjoint_neg),
        "false_positives": false_positives,
        "empirical_fp_rate": emp_fpr,
        "theoretical_fp_upper_bound": cf.theoretical_fp_bound(),
    }


def _tool_compare_with_bloom(args: dict[str, Any]) -> dict[str, Any]:
    n = int(args.get("expected_items", 0))
    p = float(args.get("target_fp_rate", 0.01))
    b = int(args.get("bucket_size", 4))
    cuckoo = _sizing_math(n, p, b, 0.9)
    # Standard Bloom filter optimal bit count m = -(n * ln p) / (ln 2)^2.
    bloom_bits = math.ceil(-(n * math.log(p)) / (math.log(2.0) ** 2))
    bloom_k = max(1, round((bloom_bits / float(n)) * math.log(2.0)))
    bloom_bpi = round(bloom_bits / float(n), 3)
    more_compact = "cuckoo" if cuckoo["bits_per_item"] < bloom_bpi else "bloom"
    return {
        "expected_items": n,
        "target_fp_rate": p,
        "cuckoo": {
            "bits_per_item": cuckoo["bits_per_item"],
            "memory_bytes": cuckoo["memory_bytes"],
            "fingerprint_bits": cuckoo["fingerprint_bits"],
            "supports_delete": True,
        },
        "bloom": {
            "bits_per_item": bloom_bpi,
            "memory_bytes": math.ceil(bloom_bits / 8.0),
            "hash_functions": bloom_k,
            "supports_delete": False,
        },
        "more_compact": more_compact,
        "recommendation": "Use Cuckoo when deletion is required or FP < 3%; use Bloom for ultra-simple append-only sets.",
    }


def _tool_stress_load_factor(args: dict[str, Any]) -> dict[str, Any]:
    cf = _CuckooFilter(
        num_buckets=int(args.get("num_buckets", 64)),
        bucket_size=int(args.get("bucket_size", 4)),
        fingerprint_bits=int(args.get("fingerprint_bits", 12)),
        max_kicks=int(args.get("max_kicks", 500)),
        seed=int(args.get("seed", 42)),
    )
    cap = cf.capacity()
    kicks_by_quartile = [0, 0, 0, 0]
    for i in range(cap + 10):
        ok, kicks = cf.insert(f"stress_item_{i}")
        q = min(3, int((cf.count / float(cap)) * 4))
        kicks_by_quartile[q] += kicks
        if not ok:
            break
    return {
        "capacity": cap,
        "items_before_failure": cf.count,
        "peak_load_factor": cf.load_factor(),
        "total_kicks": cf.total_kicks,
        "max_kicks_seen": cf.max_kicks_seen,
        "kicks_by_load_quartile": {
            "0_25%": kicks_by_quartile[0],
            "25_50%": kicks_by_quartile[1],
            "50_75%": kicks_by_quartile[2],
            "75_100%": kicks_by_quartile[3],
        },
    }


def _tool_size_filter(args: dict[str, Any]) -> dict[str, Any]:
    return _sizing_math(
        expected_items=int(args.get("expected_items", 0)),
        target_fp_rate=float(args.get("target_fp_rate", 0.01)),
        bucket_size=int(args.get("bucket_size", 4)),
        target_load_factor=float(args.get("target_load_factor", 0.9)),
    )


_HANDLERS = {
    "simulate_ops": _tool_simulate_ops,
    "measure_false_positives": _tool_measure_false_positives,
    "compare_with_bloom": _tool_compare_with_bloom,
    "stress_load_factor": _tool_stress_load_factor,
    "size_filter": _tool_size_filter,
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
    parser = argparse.ArgumentParser(description="Cuckoo Filter Simulator Lab CLI")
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
