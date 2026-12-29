"""Pure-stdlib consistent-hashing comparator (Ketama, Jump Hash, Rendezvous HRW)."""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import math
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-token-ring-sched"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "assign_ketama_ring",
        "description": "Assign keys to nodes using a Ketama virtual-node consistent hash ring.",
        "input_schema": {
            "type": "object",
            "required": ["keys", "nodes"],
            "properties": {
                "keys": {"type": "array"},
                "nodes": {"type": "array"},
                "vnodes": {"type": "integer"},
            },
        },
    },
    {
        "name": "assign_jump_hash",
        "description": "Assign keys to numbered buckets using Jump Consistent Hash.",
        "input_schema": {
            "type": "object",
            "required": ["keys", "bucket_count"],
            "properties": {
                "keys": {"type": "array"},
                "bucket_count": {"type": "integer"},
            },
        },
    },
    {
        "name": "assign_rendezvous_hrw",
        "description": "Assign keys to nodes using Rendezvous Highest Random Weight hashing.",
        "input_schema": {
            "type": "object",
            "required": ["keys", "nodes"],
            "properties": {
                "keys": {"type": "array"},
                "nodes": {"type": "array"},
            },
        },
    },
    {
        "name": "measure_churn_movement",
        "description": "Measure percentage of keys remapped when node membership changes.",
        "input_schema": {
            "type": "object",
            "required": ["keys", "nodes_before", "nodes_after"],
            "properties": {
                "keys": {"type": "array"},
                "nodes_before": {"type": "array"},
                "nodes_after": {"type": "array"},
                "algorithm": {"type": "string"},
                "vnodes": {"type": "integer"},
            },
        },
    },
    {
        "name": "compare_hash_algorithms",
        "description": "Compare Ketama, Jump Hash, and Rendezvous HRW on skew and node-add churn.",
        "input_schema": {
            "type": "object",
            "required": ["keys", "nodes"],
            "properties": {
                "keys": {"type": "array"},
                "nodes": {"type": "array"},
                "vnodes": {"type": "integer"},
            },
        },
    },
]


def _h64(text: str) -> int:
    digest = hashlib.blake2b(text.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big")


def _jump_hash(key_hash: int, num_buckets: int) -> int:
    b = -1
    j = 0
    k = key_hash & ((1 << 64) - 1)
    while j < num_buckets:
        b = j
        k = ((k * 2862933555777941757) + 1) & ((1 << 64) - 1)
        j = int((b + 1) * (float(1 << 31) / float((k >> 33) + 1)))
    return b


def _load_stats(assignments: dict[str, Any], targets: list[Any]) -> dict[str, Any]:
    counter = Counter(assignments.values())
    counts = [counter.get(t, 0) for t in targets]
    n = len(targets)
    total = len(assignments)
    mean = total / n if n else 0.0
    var = sum((c - mean) ** 2 for c in counts) / n if n else 0.0
    cv = math.sqrt(var) / mean if mean > 0 else 0.0
    max_load = max(counts) if counts else 0
    return {
        "counts": {str(t): counter.get(t, 0) for t in targets},
        "mean_load": round(mean, 2),
        "max_load": max_load,
        "min_load": min(counts) if counts else 0,
        "max_to_mean_ratio": round(max_load / mean, 3) if mean > 0 else 0.0,
        "load_cv": round(cv, 4),
    }


def _ketama_map(keys: list[str], nodes: list[str], vnodes: int) -> dict[str, str]:
    ring_points: list[tuple[int, str]] = []
    for node in nodes:
        for vn in range(vnodes):
            ring_points.append((_h64(f"{node}#{vn}"), node))
    ring_points.sort(key=lambda x: x[0])
    positions = [p[0] for p in ring_points]
    out: dict[str, str] = {}
    for key in keys:
        h = _h64(key)
        idx = bisect.bisect_left(positions, h)
        if idx == len(positions):
            idx = 0
        out[key] = ring_points[idx][1]
    return out


def _hrw_map(keys: list[str], nodes: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for key in keys:
        best_node = max(nodes, key=lambda n: (_h64(f"{key}::{n}"), n))
        out[key] = best_node
    return out


def _jump_map(keys: list[str], nodes: list[str]) -> dict[str, str]:
    n = len(nodes)
    return {key: nodes[_jump_hash(_h64(key), n)] for key in keys}


def assign_ketama_ring(args: dict[str, Any]) -> dict[str, Any]:
    """Assign keys via Ketama virtual-node ring and summarize distribution."""
    keys = [str(k) for k in (args.get("keys") or [])]
    nodes = [str(n) for n in (args.get("nodes") or [])]
    vnodes = max(1, int(args.get("vnodes", 64)))
    if not keys or not nodes:
        raise ValueError("keys and nodes must be non-empty lists")
    mapping = _ketama_map(keys, nodes, vnodes)
    stats = _load_stats(mapping, nodes)
    return {"algorithm": "ketama", "vnodes": vnodes, "key_count": len(keys), "stats": stats, "assignments": mapping}


def assign_jump_hash(args: dict[str, Any]) -> dict[str, Any]:
    """Assign keys across numbered buckets using Jump Consistent Hash."""
    keys = [str(k) for k in (args.get("keys") or [])]
    bucket_count = int(args.get("bucket_count", 0))
    if not keys or bucket_count < 1:
        raise ValueError("keys must be non-empty and bucket_count >= 1")
    mapping = {key: _jump_hash(_h64(key), bucket_count) for key in keys}
    stats = _load_stats(mapping, list(range(bucket_count)))
    return {"algorithm": "jump_hash", "bucket_count": bucket_count, "key_count": len(keys), "stats": stats, "assignments": mapping}


def assign_rendezvous_hrw(args: dict[str, Any]) -> dict[str, Any]:
    """Assign keys via stateless Rendezvous Highest Random Weight hashing."""
    keys = [str(k) for k in (args.get("keys") or [])]
    nodes = [str(n) for n in (args.get("nodes") or [])]
    if not keys or not nodes:
        raise ValueError("keys and nodes must be non-empty lists")
    mapping = _hrw_map(keys, nodes)
    stats = _load_stats(mapping, nodes)
    return {"algorithm": "rendezvous_hrw", "key_count": len(keys), "stats": stats, "assignments": mapping}


def measure_churn_movement(args: dict[str, Any]) -> dict[str, Any]:
    """Compute fraction of keys reassigned when membership changes."""
    keys = [str(k) for k in (args.get("keys") or [])]
    before = [str(n) for n in (args.get("nodes_before") or [])]
    after = [str(n) for n in (args.get("nodes_after") or [])]
    algo = str(args.get("algorithm", "ketama")).lower()
    vnodes = max(1, int(args.get("vnodes", 64)))
    if not keys or not before or not after:
        raise ValueError("keys, nodes_before, and nodes_after must be non-empty lists")

    if algo == "ketama":
        m1, m2 = _ketama_map(keys, before, vnodes), _ketama_map(keys, after, vnodes)
    elif algo == "rendezvous_hrw":
        m1, m2 = _hrw_map(keys, before), _hrw_map(keys, after)
    elif algo == "jump_hash":
        m1, m2 = _jump_map(keys, before), _jump_map(keys, after)
    else:
        raise ValueError(f"unsupported algorithm: {algo}")

    moved = sum(1 for k in keys if m1[k] != m2[k])
    ratio = moved / len(keys)
    return {
        "algorithm": algo,
        "key_count": len(keys),
        "moved_keys": moved,
        "movement_pct": round(ratio * 100.0, 2),
        "ideal_min_pct": round((1.0 / max(len(before), len(after))) * 100.0, 2),
    }


def compare_hash_algorithms(args: dict[str, Any]) -> dict[str, Any]:
    """Compare Ketama, Jump Hash, and Rendezvous HRW on skew and +1 node churn."""
    keys = [str(k) for k in (args.get("keys") or [])]
    nodes = [str(n) for n in (args.get("nodes") or [])]
    vnodes = max(1, int(args.get("vnodes", 64)))
    if not keys or not nodes:
        raise ValueError("keys and nodes must be non-empty lists")
    expanded = nodes + [f"node_new_{len(nodes)}"]

    summary: dict[str, dict[str, Any]] = {}
    for algo in ("ketama", "jump_hash", "rendezvous_hrw"):
        if algo == "ketama":
            m = _ketama_map(keys, nodes, vnodes)
        elif algo == "jump_hash":
            m = _jump_map(keys, nodes)
        else:
            m = _hrw_map(keys, nodes)
        st = _load_stats(m, nodes)
        churn = measure_churn_movement({"keys": keys, "nodes_before": nodes, "nodes_after": expanded, "algorithm": algo, "vnodes": vnodes})
        summary[algo] = {
            "load_cv": st["load_cv"],
            "max_to_mean_ratio": st["max_to_mean_ratio"],
            "add_node_movement_pct": churn["movement_pct"],
        }

    best_balance = min(summary.items(), key=lambda kv: kv[1]["load_cv"])[0]
    best_churn = min(summary.items(), key=lambda kv: kv[1]["add_node_movement_pct"])[0]
    return {"best_balance": best_balance, "best_churn": best_churn, "comparison": summary}


_DISPATCH = {
    "assign_ketama_ring": assign_ketama_ring,
    "assign_jump_hash": assign_jump_hash,
    "assign_rendezvous_hrw": assign_rendezvous_hrw,
    "measure_churn_movement": measure_churn_movement,
    "compare_hash_algorithms": compare_hash_algorithms,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with uniform response envelope."""
    handler = _DISPATCH.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments or {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description=PLUGIN_ID)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
