"""Pure-stdlib consistent-hashing memory shard router and rebalance planner."""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-memory-shard-router"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "route_keys",
        "description": "Route namespace-scoped memory keys to primary and replica shards on a consistent hash ring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shards": {"type": "array", "items": {"type": "string"}},
                "keys": {"type": "array"},
                "vnodes": {"type": "integer"},
                "replicas": {"type": "integer"},
                "shard_weights": {"type": "object"},
                "pinned_namespaces": {"type": "object"},
            },
            "required": ["shards", "keys"],
        },
    },
    {
        "name": "measure_balance",
        "description": "Measure shard load balance, skew ratio, and coefficient of variation for a key set.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shards": {"type": "array", "items": {"type": "string"}},
                "keys": {"type": "array"},
                "vnodes": {"type": "integer"},
                "shard_weights": {"type": "object"},
            },
            "required": ["shards", "keys"],
        },
    },
    {
        "name": "tune_vnodes",
        "description": "Evaluate candidate virtual-node counts to find the smallest meeting a target skew ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shards": {"type": "array", "items": {"type": "string"}},
                "keys": {"type": "array"},
                "candidates": {"type": "array", "items": {"type": "integer"}},
                "target_skew": {"type": "number"},
            },
            "required": ["shards", "keys"],
        },
    },
    {
        "name": "plan_rebalance",
        "description": "Compute exact key migrations between current and target shard topologies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_shards": {"type": "array", "items": {"type": "string"}},
                "target_shards": {"type": "array", "items": {"type": "string"}},
                "keys": {"type": "array"},
                "vnodes": {"type": "integer"},
            },
            "required": ["current_shards", "target_shards", "keys"],
        },
    },
    {
        "name": "check_isolation",
        "description": "Verify multi-tenant namespace isolation, dedicated shard pinning, and key hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shards": {"type": "array", "items": {"type": "string"}},
                "keys": {"type": "array"},
                "dedicated_namespaces": {"type": "object"},
                "forbidden_shared_namespaces": {"type": "array", "items": {"type": "string"}},
                "vnodes": {"type": "integer"},
            },
            "required": ["shards", "keys"],
        },
    },
]


def _hash64(token: str) -> int:
    """Compute a stable 64-bit unsigned integer hash via SHA-256."""
    digest = hashlib.sha256(token.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=False)


def _normalize_shards(shards: list[str]) -> list[str]:
    """Validate and deduplicate shard identifiers."""
    if not isinstance(shards, list) or not shards:
        raise ValueError("shards must be a non-empty list")
    cleaned = sorted({str(s).strip() for s in shards if str(s).strip()})
    if not cleaned:
        raise ValueError("shards must contain at least one non-empty name")
    return cleaned


def _normalize_keys(keys: list[Any]) -> list[dict[str, str]]:
    """Normalize string or {namespace, key} key entries."""
    if not isinstance(keys, list):
        raise ValueError("keys must be a list")
    out: list[dict[str, str]] = []
    for idx, raw in enumerate(keys):
        if isinstance(raw, str):
            text = raw.strip()
            if not text:
                raise ValueError(f"Key at index {idx} is empty")
            if ":" in text:
                ns, key = text.split(":", 1)
            else:
                ns, key = "default", text
        elif isinstance(raw, dict):
            ns = str(raw.get("namespace", "default") or "default").strip()
            key = str(raw.get("key", raw.get("id", ""))).strip()
            if not key:
                raise ValueError(f"Key object at index {idx} requires 'key'")
        else:
            raise ValueError(f"Key at index {idx} must be a string or object")
        out.append({"namespace": ns, "key": key, "fqk": f"{ns}:{key}"})
    return out


def _build_ring(
    shards: list[str],
    vnodes: int = 64,
    shard_weights: dict[str, float] | None = None,
) -> tuple[list[int], list[str]]:
    """Build sorted ring positions and corresponding physical shard names."""
    if vnodes < 1 or vnodes > 2048:
        raise ValueError("vnodes must be between 1 and 2048")
    ring_pairs: list[tuple[int, str]] = []
    for shard in shards:
        weight = max(0.1, float((shard_weights or {}).get(shard, 1.0)))
        count = max(1, round(vnodes * weight))
        for vn in range(count):
            ring_pairs.append((_hash64(f"{shard}#{vn}"), shard))
    ring_pairs.sort(key=lambda item: (item[0], item[1]))
    return [p[0] for p in ring_pairs], [p[1] for p in ring_pairs]


def _pick_shards(
    positions: list[int],
    owners: list[str],
    fqk: str,
    replicas: int,
    max_unique: int,
) -> list[str]:
    """Select distinct primary + replica shards clockwise from the key's ring hash."""
    if not positions:
        raise ValueError("Hash ring is empty")
    want = max(1, min(replicas, max_unique))
    idx = bisect.bisect_left(positions, _hash64(fqk))
    n = len(positions)
    picked: list[str] = []
    seen: set[str] = set()
    for step in range(n):
        shard = owners[(idx + step) % n]
        if shard not in seen:
            seen.add(shard)
            picked.append(shard)
            if len(picked) == want:
                break
    return picked


def route_keys(
    shards: list[str],
    keys: list[Any],
    vnodes: int = 64,
    replicas: int = 1,
    shard_weights: dict[str, float] | None = None,
    pinned_namespaces: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Route memory keys across shards with optional pinning and replication."""
    norm_shards = _normalize_shards(shards)
    norm_keys = _normalize_keys(keys)
    positions, owners = _build_ring(norm_shards, vnodes=vnodes, shard_weights=shard_weights)
    pins = {str(k).strip(): str(v).strip() for k, v in (pinned_namespaces or {}).items()}
    for ns, target in pins.items():
        if target not in norm_shards:
            raise ValueError(f"Pinned shard '{target}' for namespace '{ns}' not in shards")

    routes: list[dict[str, Any]] = []
    primary_counts: Counter[str] = Counter()
    for entry in norm_keys:
        ns = entry["namespace"]
        if ns in pins:
            primary = pins[ns]
            chain = [primary]
            if replicas > 1:
                fallback = _pick_shards(positions, owners, entry["fqk"], replicas + 1, len(norm_shards))
                for s in fallback:
                    if s != primary and len(chain) < min(replicas, len(norm_shards)):
                        chain.append(s)
            pinned = True
        else:
            chain = _pick_shards(positions, owners, entry["fqk"], replicas, len(norm_shards))
            primary = chain[0]
            pinned = False
        primary_counts[primary] += 1
        routes.append({
            "namespace": ns,
            "key": entry["key"],
            "fqk": entry["fqk"],
            "primary": primary,
            "replicas": chain[1:],
            "pinned": pinned,
        })

    return {
        "shard_count": len(norm_shards),
        "vnodes": vnodes,
        "replicas": replicas,
        "key_count": len(norm_keys),
        "primary_distribution": {s: primary_counts.get(s, 0) for s in norm_shards},
        "routes": routes,
    }


def _balance_stats(counts: dict[str, int]) -> dict[str, Any]:
    """Compute distribution skew ratio and coefficient of variation."""
    vals = list(counts.values())
    total = sum(vals)
    n = len(vals)
    mean = (total / n) if n else 0.0
    if mean == 0.0:
        return {
            "total_keys": total,
            "min": 0,
            "max": 0,
            "mean": 0.0,
            "std": 0.0,
            "skew_ratio": 1.0,
            "cv": 0.0,
        }
    var = sum((v - mean) ** 2 for v in vals) / n
    std = math.sqrt(var)
    return {
        "total_keys": total,
        "min": min(vals),
        "max": max(vals),
        "mean": round(mean, 2),
        "std": round(std, 2),
        "skew_ratio": round(max(vals) / mean, 4),
        "cv": round(std / mean, 4),
    }


def measure_balance(
    shards: list[str],
    keys: list[Any],
    vnodes: int = 64,
    shard_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Measure primary shard balance metrics for a key set."""
    routed = route_keys(shards, keys, vnodes=vnodes, replicas=1, shard_weights=shard_weights)
    dist = routed["primary_distribution"]
    return {
        "shard_count": routed["shard_count"],
        "vnodes": vnodes,
        "distribution": dist,
        "stats": _balance_stats(dist),
    }


def tune_vnodes(
    shards: list[str],
    keys: list[Any],
    candidates: list[int] | None = None,
    target_skew: float = 1.25,
) -> dict[str, Any]:
    """Sweep candidate virtual-node counts and recommend one meeting target_skew."""
    cands = sorted({int(x) for x in (candidates or [8, 16, 32, 64, 128, 256]) if int(x) >= 1})
    if not cands:
        raise ValueError("candidates must contain at least one positive integer")
    trials: list[dict[str, Any]] = []
    for vn in cands:
        res = measure_balance(shards, keys, vnodes=vn)
        stats = res["stats"]
        trials.append({
            "vnodes": vn,
            "skew_ratio": stats["skew_ratio"],
            "cv": stats["cv"],
            "meets_target": stats["skew_ratio"] <= target_skew,
            "distribution": res["distribution"],
        })
    passing = [t for t in trials if t["meets_target"]]
    recommended = passing[0] if passing else min(trials, key=lambda t: (t["skew_ratio"], t["vnodes"]))
    return {
        "target_skew": target_skew,
        "recommended_vnodes": recommended["vnodes"],
        "recommended_meets_target": recommended["meets_target"],
        "trials": trials,
    }


def plan_rebalance(
    current_shards: list[str],
    target_shards: list[str],
    keys: list[Any],
    vnodes: int = 64,
) -> dict[str, Any]:
    """Compute exact key movements when changing shard topology."""
    cur_routes = route_keys(current_shards, keys, vnodes=vnodes, replicas=1)
    tgt_routes = route_keys(target_shards, keys, vnodes=vnodes, replicas=1)
    cur_map = {r["fqk"]: r["primary"] for r in cur_routes["routes"]}
    tgt_map = {r["fqk"]: r["primary"] for r in tgt_routes["routes"]}
    migrations: list[dict[str, str]] = []
    flow: Counter[tuple[str, str]] = Counter()
    for fqk in sorted(cur_map.keys()):
        src = cur_map[fqk]
        dst = tgt_map[fqk]
        if src != dst:
            migrations.append({"fqk": fqk, "from_shard": src, "to_shard": dst})
            flow[(src, dst)] += 1
    total = len(cur_map)
    return {
        "current_shards": _normalize_shards(current_shards),
        "target_shards": _normalize_shards(target_shards),
        "total_keys": total,
        "moved_keys": len(migrations),
        "migration_ratio": round((len(migrations) / total) if total else 0.0, 4),
        "flow_summary": [
            {"from_shard": s, "to_shard": d, "count": cnt}
            for (s, d), cnt in sorted(flow.items())
        ],
        "migrations": migrations[:100],
    }


def check_isolation(
    shards: list[str],
    keys: list[Any],
    dedicated_namespaces: dict[str, str] | None = None,
    forbidden_shared_namespaces: list[str] | None = None,
    vnodes: int = 64,
) -> dict[str, Any]:
    """Audit tenant namespace isolation and detect shared-shard policy violations."""
    norm_shards = _normalize_shards(shards)
    norm_keys = _normalize_keys(keys)
    ded = {str(k).strip(): str(v).strip() for k, v in (dedicated_namespaces or {}).items()}
    routed = route_keys(norm_shards, keys, vnodes=vnodes, replicas=1, pinned_namespaces=ded)

    ns_by_shard: dict[str, set[str]] = defaultdict(set)
    for r in routed["routes"]:
        ns_by_shard[r["primary"]].add(r["namespace"])

    violations: list[dict[str, Any]] = []
    dedicated_shards = set(ded.values())
    for ns, shard in sorted(ded.items()):
        others = sorted(ns_by_shard.get(shard, set()) - {ns})
        if others:
            violations.append({
                "type": "dedicated_shard_co_tenancy",
                "namespace": ns,
                "shard": shard,
                "intruding_namespaces": others,
            })

    for ns in sorted({str(x).strip() for x in (forbidden_shared_namespaces or []) if str(x).strip()}):
        used_shards = sorted({r["primary"] for r in routed["routes"] if r["namespace"] == ns})
        for s in used_shards:
            others = sorted(ns_by_shard.get(s, set()) - {ns})
            if others:
                violations.append({
                    "type": "forbidden_shared_shard",
                    "namespace": ns,
                    "shard": s,
                    "co_tenants": others,
                })

    raw_key_owners: dict[str, set[str]] = defaultdict(set)
    for entry in norm_keys:
        raw_key_owners[entry["key"]].add(entry["namespace"])
    cross_ns_same_key = [
        {"key": k, "namespaces": sorted(nss)}
        for k, nss in sorted(raw_key_owners.items())
        if len(nss) > 1
    ]

    return {
        "isolated": len(violations) == 0,
        "shard_count": len(norm_shards),
        "dedicated_shard_count": len(dedicated_shards),
        "violation_count": len(violations),
        "violations": violations,
        "cross_namespace_same_key": cross_ns_same_key,
        "shard_tenants": {s: sorted(ns_by_shard.get(s, set())) for s in norm_shards},
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "route_keys":
            result = route_keys(
                args["shards"],
                args["keys"],
                vnodes=int(args.get("vnodes", 64)),
                replicas=int(args.get("replicas", 1)),
                shard_weights=args.get("shard_weights"),
                pinned_namespaces=args.get("pinned_namespaces"),
            )
        elif tool_name == "measure_balance":
            result = measure_balance(
                args["shards"],
                args["keys"],
                vnodes=int(args.get("vnodes", 64)),
                shard_weights=args.get("shard_weights"),
            )
        elif tool_name == "tune_vnodes":
            result = tune_vnodes(
                args["shards"],
                args["keys"],
                candidates=args.get("candidates"),
                target_skew=float(args.get("target_skew", 1.25)),
            )
        elif tool_name == "plan_rebalance":
            result = plan_rebalance(
                args["current_shards"],
                args["target_shards"],
                args["keys"],
                vnodes=int(args.get("vnodes", 64)),
            )
        elif tool_name == "check_isolation":
            result = check_isolation(
                args["shards"],
                args["keys"],
                dedicated_namespaces=args.get("dedicated_namespaces"),
                forbidden_shared_namespaces=args.get("forbidden_shared_namespaces"),
                vnodes=int(args.get("vnodes", 64)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Memory shard router and rebalance planner")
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
