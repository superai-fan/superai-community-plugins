"""Admission-aware cache simulator comparing LRU, FIFO, 2Q, and TinyLFU-lite."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import OrderedDict
from typing import Any

PLUGIN_ID = "superai-lru-2q-cache-sim"

_POLICIES = ("lru", "fifo", "two_q", "tinylfu_lite")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_cache",
        "description": "Replay a key access trace under LRU, FIFO, 2Q, or TinyLFU-lite.",
        "parameters": {
            "type": "object",
            "properties": {
                "trace": {"type": "array"},
                "capacity": {"type": "integer", "default": 16},
                "policy": {"type": "string", "default": "two_q"},
                "curve_points": {"type": "integer", "default": 5},
            },
            "required": ["trace"],
        },
    },
    {
        "name": "compare_policies",
        "description": "Compare LRU, FIFO, 2Q, and TinyLFU-lite on a shared trace or generated workload.",
        "parameters": {
            "type": "object",
            "properties": {
                "trace": {"type": "array"},
                "capacity": {"type": "integer", "default": 16},
                "num_requests": {"type": "integer", "default": 500},
                "key_space": {"type": "integer", "default": 80},
                "scan_prob": {"type": "number", "default": 0.2},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "generate_mixed_trace",
        "description": "Synthesize a seeded mixed Zipf + sequential scan access trace.",
        "parameters": {
            "type": "object",
            "properties": {
                "num_requests": {"type": "integer", "default": 400},
                "key_space": {"type": "integer", "default": 80},
                "zipf_skew": {"type": "number", "default": 1.1},
                "scan_prob": {"type": "number", "default": 0.2},
                "scan_burst_len": {"type": "integer", "default": 20},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "sweep_capacity",
        "description": "Sweep capacities across all four policies to build hit-ratio curves.",
        "parameters": {
            "type": "object",
            "properties": {
                "trace": {"type": "array"},
                "capacities": {"type": "array", "default": [4, 8, 16, 32]},
            },
            "required": ["trace"],
        },
    },
    {
        "name": "analyze_scan_resistance",
        "description": "Quantify hot-set hit retention before, during, and after a sequential scan burst.",
        "parameters": {
            "type": "object",
            "properties": {
                "capacity": {"type": "integer", "default": 12},
                "hot_keys": {"type": "integer", "default": 10},
                "scan_len": {"type": "integer", "default": 40},
                "warmup_reqs": {"type": "integer", "default": 120},
                "post_reqs": {"type": "integer", "default": 80},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]


def _cms_hash(key: str, row: int, width: int) -> int:
    digest = hashlib.sha256(f"{row}:{key}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % width


class _CountMinSketch:
    def __init__(self, width: int = 128, depth: int = 4, reset_threshold: int = 512) -> None:
        self.width = max(16, width)
        self.depth = max(2, depth)
        self.reset_threshold = max(64, reset_threshold)
        self.tables = [[0] * self.width for _ in range(self.depth)]
        self.seen = 0

    def increment(self, key: str) -> None:
        self.seen += 1
        for r in range(self.depth):
            idx = _cms_hash(key, r, self.width)
            if self.tables[r][idx] < 15:
                self.tables[r][idx] += 1
        if self.seen >= self.reset_threshold:
            self.seen = 0
            for r in range(self.depth):
                for c in range(self.width):
                    self.tables[r][c] >>= 1

    def estimate(self, key: str) -> int:
        return min(self.tables[r][_cms_hash(key, r, self.width)] for r in range(self.depth))


class _CacheSim:
    def __init__(self, capacity: int, policy: str) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        if policy not in _POLICIES:
            raise ValueError(f"policy must be one of {_POLICIES}")
        self.capacity = capacity
        self.policy = policy
        self.hits = 0
        self.misses = 0
        self.evictions = 0
        self.rejected = 0

        self._lru: OrderedDict[str, None] = OrderedDict()
        self._fifo: OrderedDict[str, None] = OrderedDict()

        # 2Q segments: A1in (FIFO probation), A1out (ghost FIFO), Am (LRU protected).
        self._kin = max(1, capacity // 4)
        self._kout = max(2, capacity // 2)
        self._a1in: OrderedDict[str, None] = OrderedDict()
        self._a1out: OrderedDict[str, None] = OrderedDict()
        self._am: OrderedDict[str, None] = OrderedDict()

        # TinyLFU-lite: small window LRU + main LRU guarded by Count-Min Sketch.
        self._w_cap = max(1, capacity // 5)
        self._m_cap = max(1, capacity - self._w_cap)
        self._window: OrderedDict[str, None] = OrderedDict()
        self._main: OrderedDict[str, None] = OrderedDict()
        self._cms = _CountMinSketch(width=max(64, capacity * 8), depth=4, reset_threshold=max(128, capacity * 10))

    def access(self, key: str) -> bool:
        if self.policy == "lru":
            if key in self._lru:
                self._lru.move_to_end(key)
                self.hits += 1
                return True
            self.misses += 1
            if len(self._lru) >= self.capacity:
                self._lru.popitem(last=False)
                self.evictions += 1
            self._lru[key] = None
            return False

        if self.policy == "fifo":
            if key in self._fifo:
                self.hits += 1
                return True
            self.misses += 1
            if len(self._fifo) >= self.capacity:
                self._fifo.popitem(last=False)
                self.evictions += 1
            self._fifo[key] = None
            return False

        if self.policy == "two_q":
            if key in self._am:
                self._am.move_to_end(key)
                self.hits += 1
                return True
            if key in self._a1in:
                self.hits += 1
                return True
            self.misses += 1
            if key in self._a1out:
                del self._a1out[key]
                self._two_q_reclaim()
                self._am[key] = None
                return False
            self._two_q_reclaim()
            self._a1in[key] = None
            return False

        # TinyLFU-lite
        self._cms.increment(key)
        if key in self._main:
            self._main.move_to_end(key)
            self.hits += 1
            return True
        if key in self._window:
            self._window.move_to_end(key)
            self.hits += 1
            return True
        self.misses += 1
        self._window[key] = None
        if len(self._window) > self._w_cap:
            candidate, _ = self._window.popitem(last=False)
            if len(self._main) < self._m_cap:
                self._main[candidate] = None
            else:
                victim = next(iter(self._main.keys()))
                if self._cms.estimate(candidate) >= self._cms.estimate(victim):
                    self._main.popitem(last=False)
                    self._main[candidate] = None
                    self.evictions += 1
                else:
                    self.rejected += 1
        return False

    def _two_q_reclaim(self) -> None:
        if len(self._a1in) + len(self._am) < self.capacity:
            return
        if len(self._a1in) >= self._kin or not self._am:
            victim, _ = self._a1in.popitem(last=False)
            self.evictions += 1
            self._a1out[victim] = None
            if len(self._a1out) > self._kout:
                self._a1out.popitem(last=False)
        else:
            self._am.popitem(last=False)
            self.evictions += 1


def _make_mixed_trace(
    num_requests: int,
    key_space: int,
    zipf_skew: float,
    scan_prob: float,
    scan_burst_len: int,
    seed: int,
) -> list[str]:
    if num_requests <= 0 or key_space <= 0:
        raise ValueError("num_requests and key_space must be positive")
    rng = random.Random(seed)
    weights = [1.0 / ((i + 1) ** max(0.1, zipf_skew)) for i in range(key_space)]
    total_w = sum(weights)
    cdf: list[float] = []
    acc = 0.0
    for w in weights:
        acc += w / total_w
        cdf.append(acc)

    trace: list[str] = []
    scan_cursor = key_space + 100
    while len(trace) < num_requests:
        if rng.random() < scan_prob and len(trace) + scan_burst_len <= num_requests:
            for j in range(scan_burst_len):
                trace.append(f"scan_{scan_cursor + j}")
            scan_cursor += scan_burst_len
        else:
            u = rng.random()
            chosen = 0
            for idx, c in enumerate(cdf):
                if u <= c:
                    chosen = idx
                    break
            trace.append(f"hot_{chosen}")
    return trace


def _run_trace(trace: list[str], capacity: int, policy: str, curve_points: int = 5) -> dict[str, Any]:
    sim = _CacheSim(capacity, policy)
    n = len(trace)
    step = max(1, n // max(1, curve_points))
    curve = []
    for i, k in enumerate(trace, 1):
        sim.access(k)
        if i % step == 0 or i == n:
            curve.append({"requests": i, "hit_rate": round(sim.hits / float(i), 4)})
    return {
        "policy": policy,
        "capacity": capacity,
        "requests": n,
        "hits": sim.hits,
        "misses": sim.misses,
        "hit_rate": round(sim.hits / float(max(1, n)), 4),
        "evictions": sim.evictions,
        "admissions_rejected": sim.rejected,
        "hit_ratio_curve": curve,
    }


def _tool_simulate_cache(args: dict[str, Any]) -> dict[str, Any]:
    trace = [str(x) for x in args.get("trace", [])]
    if not trace:
        raise ValueError("trace must be a non-empty list")
    return _run_trace(
        trace,
        capacity=int(args.get("capacity", 16)),
        policy=str(args.get("policy", "two_q")).lower(),
        curve_points=int(args.get("curve_points", 5)),
    )


def _tool_compare_policies(args: dict[str, Any]) -> dict[str, Any]:
    raw_trace = args.get("trace")
    if isinstance(raw_trace, list) and raw_trace:
        trace = [str(x) for x in raw_trace]
    else:
        trace = _make_mixed_trace(
            int(args.get("num_requests", 500)),
            int(args.get("key_space", 80)),
            1.1,
            float(args.get("scan_prob", 0.2)),
            20,
            int(args.get("seed", 42)),
        )
    cap = int(args.get("capacity", 16))
    rows = [_run_trace(trace, cap, pol, curve_points=4) for pol in _POLICIES]
    lru_hr = next(r["hit_rate"] for r in rows if r["policy"] == "lru")
    for r in rows:
        r["delta_vs_lru"] = round(r["hit_rate"] - lru_hr, 4)
    rows.sort(key=lambda r: (-r["hit_rate"], r["policy"]))
    return {"capacity": cap, "requests": len(trace), "winner": rows[0]["policy"], "ranking": rows}


def _tool_generate_mixed_trace(args: dict[str, Any]) -> dict[str, Any]:
    trace = _make_mixed_trace(
        int(args.get("num_requests", 400)),
        int(args.get("key_space", 80)),
        float(args.get("zipf_skew", 1.1)),
        float(args.get("scan_prob", 0.2)),
        int(args.get("scan_burst_len", 20)),
        int(args.get("seed", 42)),
    )
    scan_count = sum(1 for k in trace if k.startswith("scan_"))
    return {
        "num_requests": len(trace),
        "unique_keys": len(set(trace)),
        "scan_requests": scan_count,
        "scan_ratio": round(scan_count / float(len(trace)), 4),
        "trace": trace,
    }


def _tool_sweep_capacity(args: dict[str, Any]) -> dict[str, Any]:
    trace = [str(x) for x in args.get("trace", [])]
    if not trace:
        raise ValueError("trace must be a non-empty list")
    caps = [int(c) for c in args.get("capacities", [4, 8, 16, 32])]
    series: dict[str, list[dict[str, Any]]] = {}
    for pol in _POLICIES:
        series[pol] = [
            {"capacity": cap, "hit_rate": _run_trace(trace, cap, pol, curve_points=1)["hit_rate"]}
            for cap in caps
        ]
    return {"requests": len(trace), "capacities": caps, "curves": series}


def _tool_analyze_scan_resistance(args: dict[str, Any]) -> dict[str, Any]:
    cap = int(args.get("capacity", 12))
    hot_n = max(2, int(args.get("hot_keys", 10)))
    scan_len = max(5, int(args.get("scan_len", 40)))
    warmup = max(20, int(args.get("warmup_reqs", 120)))
    post = max(20, int(args.get("post_reqs", 80)))
    rng = random.Random(int(args.get("seed", 42)))

    warm_trace = [f"h_{rng.randrange(hot_n)}" for _ in range(warmup)]
    scan_trace = [f"s_{i}" for i in range(scan_len)]
    post_trace = [f"h_{rng.randrange(hot_n)}" for _ in range(post)]

    rows = []
    for pol in _POLICIES:
        sim = _CacheSim(cap, pol)
        for k in warm_trace:
            sim.access(k)
        warm_hr = sim.hits / float(warmup)
        for k in scan_trace:
            sim.access(k)
        hits_before_post = sim.hits
        for k in post_trace:
            sim.access(k)
        post_hr = (sim.hits - hits_before_post) / float(post)
        rows.append({
            "policy": pol,
            "warmup_hit_rate": round(warm_hr, 4),
            "post_scan_hit_rate": round(post_hr, 4),
            "retention_ratio": round(post_hr / max(0.001, warm_hr), 4),
        })
    rows.sort(key=lambda r: (-r["post_scan_hit_rate"], r["policy"]))
    return {"capacity": cap, "hot_keys": hot_n, "scan_len": scan_len, "winner": rows[0]["policy"], "ranking": rows}


_HANDLERS = {
    "simulate_cache": _tool_simulate_cache,
    "compare_policies": _tool_compare_policies,
    "generate_mixed_trace": _tool_generate_mixed_trace,
    "sweep_capacity": _tool_sweep_capacity,
    "analyze_scan_resistance": _tool_analyze_scan_resistance,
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
    parser = argparse.ArgumentParser(description="LRU/2Q/TinyLFU Cache Simulator CLI")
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
