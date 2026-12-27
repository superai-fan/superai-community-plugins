"""Pure-Python B+-tree vs LSM-tree storage engine simulator."""

from __future__ import annotations

import argparse
import bisect
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-b-tree-page-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_btree",
        "description": "Simulate B+-tree page splits, height, fill factor, and WA/RA/SA over a key workload.",
        "parameters": {
            "type": "object",
            "properties": {
                "keys": {"type": "array"},
                "num_keys": {"type": "integer", "default": 500},
                "pattern": {"type": "string", "default": "random"},
                "seed": {"type": "integer", "default": 42},
                "leaf_capacity": {"type": "integer", "default": 32},
                "page_size_bytes": {"type": "integer", "default": 4096},
                "record_size_bytes": {"type": "integer", "default": 128},
            },
        },
    },
    {
        "name": "simulate_lsm",
        "description": "Simulate LSM-tree memtable flushes and leveled or tiered compaction amplification.",
        "parameters": {
            "type": "object",
            "properties": {
                "num_keys": {"type": "integer", "default": 2000},
                "record_size_bytes": {"type": "integer", "default": 128},
                "memtable_size_bytes": {"type": "integer", "default": 65536},
                "page_size_bytes": {"type": "integer", "default": 4096},
                "size_ratio": {"type": "integer", "default": 10},
                "strategy": {"type": "string", "default": "leveled"},
                "bloom_bits_per_key": {"type": "integer", "default": 10},
                "overwrite_ratio": {"type": "number", "default": 0.1},
            },
        },
    },
    {
        "name": "compare_engines",
        "description": "Compare B+-tree and LSM (leveled & tiered) side by side on a shared workload.",
        "parameters": {
            "type": "object",
            "properties": {
                "num_keys": {"type": "integer", "default": 1000},
                "pattern": {"type": "string", "default": "random"},
                "write_ratio": {"type": "number", "default": 0.5},
                "record_size_bytes": {"type": "integer", "default": 128},
                "page_size_bytes": {"type": "integer", "default": 4096},
                "memtable_size_bytes": {"type": "integer", "default": 32768},
                "size_ratio": {"type": "integer", "default": 8},
                "overwrite_ratio": {"type": "number", "default": 0.1},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "sweep_tuning",
        "description": "Sweep B+-tree page sizes or LSM size ratios and rank configurations by blended I/O cost.",
        "parameters": {
            "type": "object",
            "properties": {
                "engine": {"type": "string", "default": "lsm_leveled"},
                "values": {"type": "array"},
                "num_keys": {"type": "integer", "default": 2000},
                "record_size_bytes": {"type": "integer", "default": 128},
                "memtable_size_bytes": {"type": "integer", "default": 32768},
                "write_ratio": {"type": "number", "default": 0.6},
            },
        },
    },
    {
        "name": "recommend_engine",
        "description": "Recommend the best storage engine and starter tuning parameters from workload ratios.",
        "parameters": {
            "type": "object",
            "properties": {
                "write_ratio": {"type": "number", "default": 0.5},
                "point_lookup_ratio": {"type": "number", "default": 0.3},
                "range_scan_ratio": {"type": "number", "default": 0.2},
                "overwrite_ratio": {"type": "number", "default": 0.1},
                "max_space_amp": {"type": "number", "default": 2.0},
            },
        },
    },
]


def _generate_keys(num_keys: int, pattern: str, seed: int) -> list[int]:
    if num_keys <= 0:
        raise ValueError("num_keys must be positive")
    rng = random.Random(seed)
    if pattern == "sequential":
        return list(range(num_keys))
    if pattern == "reverse":
        return list(range(num_keys - 1, -1, -1))
    if pattern == "random":
        keys = list(range(num_keys))
        rng.shuffle(keys)
        return keys
    if pattern == "skewed":
        hot = max(1, num_keys // 10)
        return [rng.randrange(hot) if rng.random() < 0.7 else rng.randrange(num_keys) for _ in range(num_keys)]
    raise ValueError("pattern must be 'sequential', 'reverse', 'random', or 'skewed'")


class _LeafNode:
    __slots__ = ("keys", "nxt")

    def __init__(self, keys: list[int] | None = None) -> None:
        self.keys: list[int] = list(keys) if keys else []
        self.nxt: _LeafNode | None = None


class _BPlusTreeSim:
    """Simplified B+-tree tracking real leaf and internal splits."""

    def __init__(self, leaf_capacity: int) -> None:
        self.leaf_capacity = max(4, leaf_capacity)
        self.leaves: list[_LeafNode] = [_LeafNode()]
        self.leaf_splits = 0
        self.internal_splits = 0
        self.updates = 0
        self.inserts = 0
        self.pages_written = 0
        self._leaf_max_keys: list[int] = []  # kept lazily or via parallel list
        self._sorted_leaves: list[_LeafNode] = [self.leaves[0]]
        self._dividers: list[int] = []

    def insert(self, key: int) -> None:
        idx = bisect.bisect_right(self._dividers, key)
        leaf = self._sorted_leaves[idx]
        pos = bisect.bisect_left(leaf.keys, key)
        if pos < len(leaf.keys) and leaf.keys[pos] == key:
            self.updates += 1
            self.pages_written += 1
            return
        leaf.keys.insert(pos, key)
        self.inserts += 1
        self.pages_written += 1
        if len(leaf.keys) > self.leaf_capacity:
            mid = len(leaf.keys) // 2
            right_keys = leaf.keys[mid:]
            leaf.keys = leaf.keys[:mid]
            new_leaf = _LeafNode(right_keys)
            new_leaf.nxt = leaf.nxt
            leaf.nxt = new_leaf
            self.leaves.append(new_leaf)
            self._sorted_leaves.insert(idx + 1, new_leaf)
            self._dividers.insert(idx, right_keys[0])
            self.leaf_splits += 1
            # Splitting creates one new leaf and rewrites both + updates parent.
            self.pages_written += 2

    def height(self) -> int:
        count = len(self.leaves)
        fanout = max(4, self.leaf_capacity)
        h = 1
        while count > 1:
            count = math.ceil(count / fanout)
            h += 1
        return h

    def internal_pages(self) -> int:
        count = len(self.leaves)
        fanout = max(4, self.leaf_capacity)
        internal = 0
        while count > 1:
            count = math.ceil(count / fanout)
            internal += count
        return internal


def _simulate_btree_core(
    keys: list[int],
    leaf_capacity: int,
    page_size_bytes: int,
    record_size_bytes: int,
) -> dict[str, Any]:
    if leaf_capacity < 4:
        raise ValueError("leaf_capacity must be >= 4")
    if page_size_bytes < 512 or record_size_bytes <= 0:
        raise ValueError("invalid page_size_bytes or record_size_bytes")

    tree = _BPlusTreeSim(leaf_capacity)
    for k in keys:
        tree.insert(k)

    leaf_count = len(tree.leaves)
    internal_count = tree.internal_pages()
    total_pages = leaf_count + internal_count
    live_keys = tree.inserts
    logical_bytes = max(1, len(keys) * record_size_bytes)
    live_bytes = max(1, live_keys * record_size_bytes)
    physical_bytes_written = tree.pages_written * page_size_bytes
    disk_bytes = total_pages * page_size_bytes

    avg_fill = round(live_keys / float(leaf_count * leaf_capacity), 4) if leaf_count else 0.0
    height = tree.height()
    wa = round(physical_bytes_written / float(logical_bytes), 4)
    ra = round(float(height), 4)
    sa = round(disk_bytes / float(live_bytes), 4)
    return {
        "engine": "btree",
        "key_ops": len(keys),
        "unique_keys": live_keys,
        "updates": tree.updates,
        "height": height,
        "leaf_pages": leaf_count,
        "internal_pages": internal_count,
        "total_pages": total_pages,
        "leaf_splits": tree.leaf_splits,
        "avg_leaf_fill": avg_fill,
        "pages_written": tree.pages_written,
        "amplification": {
            "write_amp": wa,
            "read_amp": ra,
            "space_amp": sa,
        },
    }


def _bloom_fpr(bits_per_key: int) -> float:
    if bits_per_key <= 0:
        return 1.0
    # Standard optimal k Bloom filter FPR: (0.6185)^m
    return round(min(1.0, math.pow(0.6185, float(bits_per_key))), 6)


def _simulate_lsm_core(
    num_keys: int,
    record_size_bytes: int,
    memtable_size_bytes: int,
    page_size_bytes: int,
    size_ratio: int,
    strategy: str,
    bloom_bits_per_key: int,
    overwrite_ratio: float,
) -> dict[str, Any]:
    if num_keys <= 0 or record_size_bytes <= 0 or memtable_size_bytes <= 0 or page_size_bytes <= 0:
        raise ValueError("sizes and num_keys must be positive")
    if size_ratio < 2:
        raise ValueError("size_ratio must be >= 2")
    if strategy not in ("leveled", "tiered"):
        raise ValueError("strategy must be 'leveled' or 'tiered'")
    if not (0.0 <= overwrite_ratio < 1.0):
        raise ValueError("overwrite_ratio must be in [0, 1)")

    logical_bytes = num_keys * record_size_bytes
    flushes = max(1, math.ceil(logical_bytes / float(memtable_size_bytes)))
    live_bytes = max(record_size_bytes, int(logical_bytes * (1.0 - overwrite_ratio)))

    # Level capacities grow geometrically by size_ratio starting at memtable_size.
    level_bytes: list[int] = []
    compactions = 0
    compacted_bytes_written = 0

    for _ in range(flushes):
        if not level_bytes:
            level_bytes.append(memtable_size_bytes)
        else:
            level_bytes[0] += memtable_size_bytes
        lvl = 0
        while lvl < len(level_bytes):
            cap = memtable_size_bytes * (size_ratio ** (lvl + 1))
            if level_bytes[lvl] > cap:
                compactions += 1
                moved = level_bytes[lvl]
                if lvl + 1 >= len(level_bytes):
                    level_bytes.append(0)
                if strategy == "leveled":
                    # Merge into overlapping target level slice.
                    overlap = min(level_bytes[lvl + 1], cap) if level_bytes[lvl + 1] else 0
                    reclaimed = int((moved + overlap) * overwrite_ratio * 0.5)
                    written = max(memtable_size_bytes, moved + overlap - reclaimed)
                    compacted_bytes_written += written
                    level_bytes[lvl + 1] = max(memtable_size_bytes, level_bytes[lvl + 1] + moved - reclaimed)
                    level_bytes[lvl] = 0
                else:
                    # Tiered merges all runs once per level capacity without re-merging target repeatedly.
                    reclaimed = int(moved * overwrite_ratio * 0.4)
                    written = max(memtable_size_bytes, moved - reclaimed)
                    compacted_bytes_written += written
                    level_bytes[lvl + 1] += written
                    level_bytes[lvl] = 0
                lvl += 1
            else:
                break

    total_written = logical_bytes + compacted_bytes_written  # WAL/flush + compaction rewrites
    disk_bytes = max(live_bytes, sum(level_bytes))
    num_levels = max(1, len([b for b in level_bytes if b > 0]))
    fpr = _bloom_fpr(bloom_bits_per_key)

    # Expected point-lookup disk page reads: L0 runs + non-zero levels * bloom FPR + 1 hit read.
    if strategy == "leveled":
        ra = round(1.0 + max(0, num_levels - 1) * fpr + 0.5 * fpr, 4)
    else:
        ra = round(1.0 + num_levels * (size_ratio * 0.5) * fpr, 4)
    wa = round(total_written / float(logical_bytes), 4)
    sa = round(disk_bytes / float(live_bytes), 4)

    return {
        "engine": f"lsm_{strategy}",
        "strategy": strategy,
        "num_keys": num_keys,
        "flushes": flushes,
        "compactions": compactions,
        "num_levels": num_levels,
        "level_bytes": level_bytes,
        "bloom_fpr": fpr,
        "bytes_written": total_written,
        "disk_bytes": disk_bytes,
        "amplification": {
            "write_amp": wa,
            "read_amp": ra,
            "space_amp": sa,
        },
    }


def _tool_simulate_btree(args: dict[str, Any]) -> dict[str, Any]:
    raw_keys = args.get("keys")
    if isinstance(raw_keys, list) and raw_keys:
        keys = [int(k) for k in raw_keys]
    else:
        keys = _generate_keys(int(args.get("num_keys", 500)), str(args.get("pattern", "random")), int(args.get("seed", 42)))
    page_size = int(args.get("page_size_bytes", 4096))
    rec_size = int(args.get("record_size_bytes", 128))
    default_cap = max(4, page_size // max(1, rec_size))
    leaf_cap = int(args.get("leaf_capacity", default_cap))
    return _simulate_btree_core(keys, leaf_cap, page_size, rec_size)


def _tool_simulate_lsm(args: dict[str, Any]) -> dict[str, Any]:
    return _simulate_lsm_core(
        num_keys=int(args.get("num_keys", 2000)),
        record_size_bytes=int(args.get("record_size_bytes", 128)),
        memtable_size_bytes=int(args.get("memtable_size_bytes", 65536)),
        page_size_bytes=int(args.get("page_size_bytes", 4096)),
        size_ratio=int(args.get("size_ratio", 10)),
        strategy=str(args.get("strategy", "leveled")),
        bloom_bits_per_key=int(args.get("bloom_bits_per_key", 10)),
        overwrite_ratio=float(args.get("overwrite_ratio", 0.1)),
    )


def _tool_compare_engines(args: dict[str, Any]) -> dict[str, Any]:
    num_keys = int(args.get("num_keys", 1000))
    pattern = str(args.get("pattern", "random"))
    write_ratio = float(args.get("write_ratio", 0.5))
    if not (0.0 <= write_ratio <= 1.0):
        raise ValueError("write_ratio must be in [0, 1]")
    rec_size = int(args.get("record_size_bytes", 128))
    page_size = int(args.get("page_size_bytes", 4096))
    mem_size = int(args.get("memtable_size_bytes", 32768))
    ratio = int(args.get("size_ratio", 8))
    overwrite = float(args.get("overwrite_ratio", 0.1))
    seed = int(args.get("seed", 42))

    keys = _generate_keys(num_keys, pattern, seed)
    leaf_cap = max(4, page_size // max(1, rec_size))
    bt = _simulate_btree_core(keys, leaf_cap, page_size, rec_size)
    lsm_lv = _simulate_lsm_core(num_keys, rec_size, mem_size, page_size, ratio, "leveled", 10, overwrite)
    lsm_ti = _simulate_lsm_core(num_keys, rec_size, mem_size, page_size, ratio, "tiered", 10, overwrite)

    read_ratio = 1.0 - write_ratio
    scored = []
    for res in (bt, lsm_lv, lsm_ti):
        amp = res["amplification"]
        io_cost = round(write_ratio * amp["write_amp"] + read_ratio * amp["read_amp"] + 0.15 * amp["space_amp"], 4)
        scored.append({"engine": res["engine"], "blended_cost": io_cost, "amplification": amp})
    scored.sort(key=lambda x: x["blended_cost"])
    return {
        "workload": {"num_keys": num_keys, "pattern": pattern, "write_ratio": write_ratio, "read_ratio": round(read_ratio, 4)},
        "winner": scored[0]["engine"],
        "ranking": scored,
        "details": {"btree": bt, "lsm_leveled": lsm_lv, "lsm_tiered": lsm_ti},
    }


def _tool_sweep_tuning(args: dict[str, Any]) -> dict[str, Any]:
    engine = str(args.get("engine", "lsm_leveled"))
    num_keys = int(args.get("num_keys", 2000))
    rec_size = int(args.get("record_size_bytes", 128))
    mem_size = int(args.get("memtable_size_bytes", 32768))
    write_ratio = float(args.get("write_ratio", 0.6))
    read_ratio = 1.0 - write_ratio

    raw_vals = args.get("values")
    rows: list[dict[str, Any]] = []
    if engine == "btree":
        vals = [int(v) for v in raw_vals] if isinstance(raw_vals, list) and raw_vals else [2048, 4096, 8192, 16384]
        keys = _generate_keys(num_keys, "random", 42)
        for psize in vals:
            res = _simulate_btree_core(keys, max(4, psize // max(1, rec_size)), psize, rec_size)
            amp = res["amplification"]
            cost = round(write_ratio * amp["write_amp"] + read_ratio * amp["read_amp"], 4)
            rows.append({"param": "page_size_bytes", "value": psize, "blended_cost": cost, "amplification": amp})
    elif engine in ("lsm_leveled", "lsm_tiered"):
        strat = "leveled" if engine == "lsm_leveled" else "tiered"
        vals = [int(v) for v in raw_vals] if isinstance(raw_vals, list) and raw_vals else [4, 6, 8, 10, 12]
        for ratio in vals:
            res = _simulate_lsm_core(num_keys, rec_size, mem_size, 4096, ratio, strat, 10, 0.1)
            amp = res["amplification"]
            cost = round(write_ratio * amp["write_amp"] + read_ratio * amp["read_amp"], 4)
            rows.append({"param": "size_ratio", "value": ratio, "blended_cost": cost, "amplification": amp})
    else:
        raise ValueError("engine must be 'btree', 'lsm_leveled', or 'lsm_tiered'")

    rows.sort(key=lambda r: r["blended_cost"])
    return {"engine": engine, "best": rows[0], "results": rows}


def _tool_recommend_engine(args: dict[str, Any]) -> dict[str, Any]:
    w = float(args.get("write_ratio", 0.5))
    pt = float(args.get("point_lookup_ratio", 0.3))
    rng = float(args.get("range_scan_ratio", 0.2))
    ov = float(args.get("overwrite_ratio", 0.1))
    max_sa = float(args.get("max_space_amp", 2.0))

    scores = {
        "btree": 0.6 * rng + 0.5 * pt + (0.2 if max_sa <= 1.5 else 0.0) - 0.35 * w,
        "lsm_leveled": 0.55 * w + 0.45 * pt + 0.25 * ov + (0.2 if max_sa <= 1.6 else 0.0) - 0.15 * rng,
        "lsm_tiered": 0.85 * w + 0.2 * ov - 0.35 * pt - 0.25 * rng - (0.35 if max_sa < 1.8 else 0.0),
    }
    ordered = sorted(scores.items(), key=lambda kv: -kv[1])
    best = ordered[0][0]
    tuning = {
        "btree": {"page_size_bytes": 16384 if rng >= 0.35 else 8192, "fill_factor_target": 0.8},
        "lsm_leveled": {"size_ratio": 10, "bloom_bits_per_key": 10, "memtable_mb": 64},
        "lsm_tiered": {"size_ratio": 4, "bloom_bits_per_key": 12, "memtable_mb": 128},
    }[best]
    return {
        "recommended_engine": best,
        "scores": {k: round(v, 4) for k, v in ordered},
        "suggested_tuning": tuning,
    }


_HANDLERS = {
    "simulate_btree": _tool_simulate_btree,
    "simulate_lsm": _tool_simulate_lsm,
    "compare_engines": _tool_compare_engines,
    "sweep_tuning": _tool_sweep_tuning,
    "recommend_engine": _tool_recommend_engine,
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
    parser = argparse.ArgumentParser(description="B+-Tree vs LSM Storage Simulator CLI")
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
