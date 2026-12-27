"""Pure-Python Quotient-Filter-lite probabilistic set with zero-rehash merge."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-bloom-quotient"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_ops",
        "description": "Run insert, lookup, and delete operations on a Quotient-Filter-lite table.",
        "parameters": {
            "type": "object",
            "properties": {
                "inserts": {"type": "array", "default": []},
                "lookups": {"type": "array", "default": []},
                "deletes": {"type": "array", "default": []},
                "q_bits": {"type": "integer", "default": 6},
                "r_bits": {"type": "integer", "default": 8},
            },
        },
    },
    {
        "name": "cluster_stats",
        "description": "Inspect cluster counts, run lengths, and fragmentation telemetry.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "q_bits": {"type": "integer", "default": 6},
                "r_bits": {"type": "integer", "default": 8},
            },
            "required": ["items"],
        },
    },
    {
        "name": "merge_filters",
        "description": "Merge two Quotient Filters via canonical (q, r) metadata extraction with zero rehashing.",
        "parameters": {
            "type": "object",
            "properties": {
                "items_left": {"type": "array"},
                "items_right": {"type": "array"},
                "queries": {"type": "array", "default": []},
                "q_bits": {"type": "integer", "default": 6},
                "r_bits": {"type": "integer", "default": 8},
            },
            "required": ["items_left", "items_right"],
        },
    },
    {
        "name": "measure_fp_rate",
        "description": "Measure empirical vs theoretical false-positive rate and verify zero false negatives.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "negative_items": {"type": "array"},
                "q_bits": {"type": "integer", "default": 7},
                "r_bits": {"type": "integer", "default": 6},
            },
            "required": ["items", "negative_items"],
        },
    },
    {
        "name": "size_quotient",
        "description": "Compute recommended (q_bits, r_bits) and compare bits/element against Bloom filters.",
        "parameters": {
            "type": "object",
            "properties": {
                "expected_items": {"type": "integer"},
                "target_fp_rate": {"type": "number", "default": 0.01},
                "target_load_factor": {"type": "number", "default": 0.75},
            },
            "required": ["expected_items"],
        },
    },
]


def _fp_pair(item: str, q_bits: int, r_bits: int) -> tuple[int, int]:
    digest = hashlib.sha256(f"qf:{item}".encode("utf-8")).digest()
    val = int.from_bytes(digest[:8], "big")
    mask_r = (1 << r_bits) - 1
    mask_q = (1 << q_bits) - 1
    rem = val & mask_r
    quot = (val >> r_bits) & mask_q
    return quot, rem


class _Slot:
    __slots__ = ("occupied", "continuation", "shifted", "remainder")

    def __init__(self) -> None:
        self.occupied = False
        self.continuation = False
        self.shifted = False
        self.remainder: int | None = None

    @property
    def is_empty(self) -> bool:
        return self.remainder is None

    @property
    def is_cluster_start(self) -> bool:
        return self.occupied and not self.continuation and not self.shifted


class _QuotientFilter:
    """Canonical Quotient Filter supporting insert, lookup, delete, and zero-rehash merge."""

    def __init__(self, q_bits: int = 6, r_bits: int = 8) -> None:
        if not (2 <= q_bits <= 14):
            raise ValueError("q_bits must be between 2 and 14")
        if not (4 <= r_bits <= 24):
            raise ValueError("r_bits must be between 4 and 24")
        self.q_bits = q_bits
        self.r_bits = r_bits
        self.size = 1 << q_bits
        self.slots = [_Slot() for _ in range(self.size)]
        self.count = 0

    def _find_run_start(self, quot: int) -> int:
        # Step back to cluster start.
        b = quot
        steps = 0
        while self.slots[b].shifted and steps < self.size:
            b = (b - 1) % self.size
            steps += 1
        # Step forward skipping runs belonging to occupied buckets < quot.
        s = b
        while b != quot:
            s = (s + 1) % self.size
            while self.slots[s].continuation:
                s = (s + 1) % self.size
            b = (b + 1) % self.size
            while b != quot and not self.slots[b].occupied:
                b = (b + 1) % self.size
        return s

    def insert_pair(self, quot: int, rem: int) -> bool:
        if self.count >= self.size:
            return False
        s_q = self.slots[quot]
        if s_q.is_empty and not s_q.occupied:
            s_q.occupied = True
            s_q.remainder = rem
            self.count += 1
            return True

        pairs = self.extract_pairs()
        if (quot, rem) in pairs:
            return False
        pairs.add((quot, rem))
        self._load_canonical_pairs(pairs)
        return True

    def _find_insertion_slot(self, quot: int) -> int:
        pos = quot
        while not self.slots[pos].is_empty:
            pos = (pos + 1) % self.size
        return pos

    def _load_canonical_pairs(self, pairs: set[tuple[int, int]]) -> None:
        self.slots = [_Slot() for _ in range(self.size)]
        self.count = 0
        by_q: dict[int, list[int]] = {}
        for q, r in sorted(pairs):
            by_q.setdefault(q, []).append(r)

        for q in sorted(by_q.keys()):
            self.slots[q].occupied = True
            rems = sorted(by_q[q])
            pos = q
            while not self.slots[pos].is_empty:
                pos = (pos + 1) % self.size
            for idx, r in enumerate(rems):
                if not self.slots[pos].is_empty:
                    pos = (pos + 1) % self.size
                slot = self.slots[pos]
                slot.remainder = r
                slot.continuation = idx > 0
                slot.shifted = (pos != q)
                self.count += 1
                pos = (pos + 1) % self.size

    def extract_pairs(self) -> set[tuple[int, int]]:
        """Reconstruct canonical (quotient, remainder) pairs purely from table metadata."""
        pairs: set[tuple[int, int]] = set()
        if self.count == 0:
            return pairs
        # Find an empty slot to start a clean linear sweep so clusters never wrap mid-scan.
        start = 0
        for i in range(self.size):
            if self.slots[i].is_empty:
                start = (i + 1) % self.size
                break
        q_queue: list[int] = []
        cur_q: int | None = None
        for offset in range(self.size):
            idx = (start + offset) % self.size
            slot = self.slots[idx]
            if slot.occupied:
                q_queue.append(idx)
            if slot.is_empty:
                cur_q = None
                q_queue.clear()
                continue
            if not slot.continuation:
                cur_q = q_queue.pop(0) if q_queue else idx
            if cur_q is not None and slot.remainder is not None:
                pairs.add((cur_q, slot.remainder))
        return pairs

    def lookup_pair(self, quot: int, rem: int) -> bool:
        if not self.slots[quot].occupied:
            return False
        return (quot, rem) in self.extract_pairs()

    def delete_pair(self, quot: int, rem: int) -> bool:
        pairs = self.extract_pairs()
        if (quot, rem) not in pairs:
            return False
        pairs.remove((quot, rem))
        self._load_canonical_pairs(pairs)
        return True

    def insert(self, item: str) -> bool:
        return self.insert_pair(*_fp_pair(item, self.q_bits, self.r_bits))

    def lookup(self, item: str) -> bool:
        return self.lookup_pair(*_fp_pair(item, self.q_bits, self.r_bits))

    def delete(self, item: str) -> bool:
        return self.delete_pair(*_fp_pair(item, self.q_bits, self.r_bits))

    def cluster_metrics(self) -> dict[str, Any]:
        lengths: list[int] = []
        cur = 0
        for slot in self.slots:
            if not slot.is_empty:
                cur += 1
            elif cur > 0:
                lengths.append(cur)
                cur = 0
        if cur > 0:
            lengths.append(cur)
        runs = sum(1 for s in self.slots if not s.is_empty and not s.continuation)
        avg_c = round(sum(lengths) / float(len(lengths)), 4) if lengths else 0.0
        lf = round(self.count / float(self.size), 4)
        return {
            "capacity": self.size,
            "items_stored": self.count,
            "load_factor": lf,
            "cluster_count": len(lengths),
            "run_count": runs,
            "max_cluster_length": max(lengths, default=0),
            "avg_cluster_length": avg_c,
            "fragmentation_warning": lf > 0.75 or (max(lengths, default=0) > max(8, self.size // 4)),
        }


def _tool_simulate_ops(args: dict[str, Any]) -> dict[str, Any]:
    qf = _QuotientFilter(int(args.get("q_bits", 6)), int(args.get("r_bits", 8)))
    inserted = sum(1 for x in args.get("inserts", []) if qf.insert(str(x)))
    lookups = {str(x): qf.lookup(str(x)) for x in args.get("lookups", [])}
    deletes = {str(x): qf.delete(str(x)) for x in args.get("deletes", [])}
    return {
        "q_bits": qf.q_bits,
        "r_bits": qf.r_bits,
        "inserted_unique": inserted,
        "lookup_results": lookups,
        "delete_results": deletes,
        "metrics": qf.cluster_metrics(),
    }


def _tool_cluster_stats(args: dict[str, Any]) -> dict[str, Any]:
    items = [str(x) for x in args.get("items", [])]
    if not items:
        raise ValueError("items must be a non-empty list")
    qf = _QuotientFilter(int(args.get("q_bits", 6)), int(args.get("r_bits", 8)))
    for it in items:
        qf.insert(it)
    return qf.cluster_metrics()


def _tool_merge_filters(args: dict[str, Any]) -> dict[str, Any]:
    q_bits = int(args.get("q_bits", 6))
    r_bits = int(args.get("r_bits", 8))
    left = _QuotientFilter(q_bits, r_bits)
    right = _QuotientFilter(q_bits, r_bits)
    for it in args.get("items_left", []):
        left.insert(str(it))
    for it in args.get("items_right", []):
        right.insert(str(it))
    merged_pairs = left.extract_pairs() | right.extract_pairs()
    merged = _QuotientFilter(q_bits, r_bits)
    if len(merged_pairs) > merged.size:
        raise ValueError("merged fingerprint count exceeds table capacity")
    merged._load_canonical_pairs(merged_pairs)
    lookups = {str(x): merged.lookup(str(x)) for x in args.get("queries", [])}
    return {
        "left_count": left.count,
        "right_count": right.count,
        "merged_count": merged.count,
        "zero_rehash": True,
        "lookup_results": lookups,
        "metrics": merged.cluster_metrics(),
    }


def _tool_measure_fp_rate(args: dict[str, Any]) -> dict[str, Any]:
    items = [str(x) for x in args.get("items", [])]
    negs = [str(x) for x in args.get("negative_items", [])]
    if not items or not negs:
        raise ValueError("items and negative_items must be non-empty lists")
    qf = _QuotientFilter(int(args.get("q_bits", 7)), int(args.get("r_bits", 6)))
    stored = [it for it in items if qf.insert(it) or qf.lookup(it)]
    fn = sum(1 for it in stored if not qf.lookup(it))
    pos_set = set(items)
    disjoint = [x for x in negs if x not in pos_set]
    fp = sum(1 for x in disjoint if qf.lookup(x))
    lf = qf.count / float(qf.size)
    theo_fp = 1.0 - math.exp(-lf / float(1 << qf.r_bits))
    return {
        "stored_fingerprints": qf.count,
        "load_factor": round(lf, 4),
        "false_negatives": fn,
        "negative_probes": len(disjoint),
        "false_positives": fp,
        "empirical_fp_rate": round(fp / float(max(1, len(disjoint))), 6),
        "theoretical_fp_rate": round(theo_fp, 6),
    }


def _tool_size_quotient(args: dict[str, Any]) -> dict[str, Any]:
    n = int(args["expected_items"])
    fp = float(args.get("target_fp_rate", 0.01))
    alpha = float(args.get("target_load_factor", 0.75))
    if n <= 0 or not (0.0 < fp < 1.0) or not (0.1 <= alpha <= 0.95):
        raise ValueError("invalid expected_items, target_fp_rate, or target_load_factor")
    q_bits = max(2, math.ceil(math.log2(n / alpha)))
    slots = 1 << q_bits
    r_bits = max(4, math.ceil(math.log2(alpha / fp)))
    bits_per_slot = r_bits + 3  # 3 metadata bits
    qf_bits = slots * bits_per_slot
    bloom_bits = math.ceil(-(n * math.log(fp)) / (math.log(2.0) ** 2))
    return {
        "expected_items": n,
        "target_fp_rate": fp,
        "q_bits": q_bits,
        "r_bits": r_bits,
        "table_slots": slots,
        "quotient_bits_per_item": round(qf_bits / float(n), 3),
        "bloom_bits_per_item": round(bloom_bits / float(n), 3),
        "memory_bytes": math.ceil(qf_bits / 8.0),
    }


_HANDLERS = {
    "simulate_ops": _tool_simulate_ops,
    "cluster_stats": _tool_cluster_stats,
    "merge_filters": _tool_merge_filters,
    "measure_fp_rate": _tool_measure_fp_rate,
    "size_quotient": _tool_size_quotient,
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
    parser = argparse.ArgumentParser(description="Quotient Filter Memory Set CLI")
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
