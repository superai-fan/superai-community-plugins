"""Client LocalStorage/IndexedDB Quota Planner - stdlib only.

Audits browser and mobile offline storage quotas, simulates LRU/LFU/TTL eviction
policies, validates schema migration chains, and builds quota-exceeded recovery
playbooks.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-offline-storage-qa"

ENGINE_SPECS: dict[str, dict[str, Any]] = {
    "localstorage": {"label": "Web localStorage", "default_quota_bytes": 5 * 1024 * 1024, "overhead_factor": 2.0},
    "sessionstorage": {"label": "Web sessionStorage", "default_quota_bytes": 5 * 1024 * 1024, "overhead_factor": 2.0},
    "indexeddb": {"label": "Web IndexedDB", "default_quota_bytes": 50 * 1024 * 1024, "overhead_factor": 1.25},
    "cache_api": {"label": "Service Worker Cache API", "default_quota_bytes": 100 * 1024 * 1024, "overhead_factor": 1.10},
    "sqlite_mobile": {"label": "Mobile Embedded SQLite", "default_quota_bytes": 250 * 1024 * 1024, "overhead_factor": 1.20},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_storage_quota",
        "description": "Audit offline store usage (including UTF-16/index overhead) against engine quota limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "engine": {"type": "string", "enum": list(ENGINE_SPECS.keys()), "description": "Storage engine preset."},
                "stores": {"type": "array", "description": "List of {name, bytes, priority, evictable} store dicts."},
                "quota_bytes_override": {"type": "integer", "description": "Optional custom quota limit in bytes."},
                "warn_pct": {"type": "number", "description": "Utilization warning threshold percent (default 80.0)."},
            },
            "required": ["engine", "stores"],
        },
    },
    {
        "name": "simulate_eviction_policy",
        "description": "Simulate LRU, LFU, or TTL cache eviction over an access trace and report hit rate and evictions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "string", "enum": ["lru", "lfu", "ttl"], "description": "Eviction strategy."},
                "capacity_bytes": {"type": "integer", "description": "Maximum cache byte capacity."},
                "events": {"type": "array", "description": "List of {key, bytes, ts, op} trace events."},
                "ttl_seconds": {"type": "integer", "description": "TTL lifetime for ttl policy (default 300)."},
            },
            "required": ["policy", "capacity_bytes", "events"],
        },
    },
    {
        "name": "validate_schema_migrations",
        "description": "Validate offline DB schema-version migration chains for missing steps, duplicates, and rollback hints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_version": {"type": "integer", "description": "Persisted client schema version."},
                "target_version": {"type": "integer", "description": "Target app schema version."},
                "migrations": {"type": "array", "description": "List of {from_version, to_version, idempotent, has_rollback} dicts."},
            },
            "required": ["current_version", "target_version", "migrations"],
        },
    },
    {
        "name": "plan_quota_recovery",
        "description": "Generate ordered cleanup and eviction steps to reclaim offline storage back under a target watermark.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "engine": {"type": "string", "enum": list(ENGINE_SPECS.keys()), "description": "Storage engine preset."},
                "stores": {"type": "array", "description": "List of {name, bytes, priority, evictable} dicts."},
                "target_free_pct": {"type": "number", "description": "Desired free quota percentage after cleanup (default 30.0)."},
                "quota_bytes_override": {"type": "integer", "description": "Optional custom quota limit in bytes."},
            },
            "required": ["engine", "stores"],
        },
    },
]


def audit_storage_quota(
    engine: str,
    stores: list[dict[str, Any]],
    quota_bytes_override: int | None = None,
    warn_pct: float = 80.0,
) -> dict[str, Any]:
    """Audit offline store byte usage against engine quota including overhead."""
    eng = str(engine or "").strip().lower()
    if eng not in ENGINE_SPECS:
        raise ValueError(f"Unsupported engine '{eng}'")
    if not isinstance(stores, list) or not stores:
        raise ValueError("stores must be a non-empty list")

    spec = ENGINE_SPECS[eng]
    quota = int(quota_bytes_override if quota_bytes_override is not None else spec["default_quota_bytes"])
    if quota <= 0:
        raise ValueError("quota must be positive")
    factor = float(spec["overhead_factor"])

    raw_total = 0
    eff_total = 0
    breakdown: list[dict[str, Any]] = []
    for idx, st in enumerate(stores):
        if not isinstance(st, dict):
            raise ValueError(f"stores[{idx}] must be an object")
        sname = str(st.get("name") or f"store-{idx + 1}").strip()
        b = st.get("bytes", 0)
        if isinstance(b, bool) or not isinstance(b, int) or b < 0:
            raise ValueError(f"store '{sname}': bytes must be a non-negative integer")
        eff_b = int(round(b * factor))
        raw_total += b
        eff_total += eff_b
        breakdown.append(
            {
                "name": sname,
                "raw_bytes": b,
                "effective_bytes": eff_b,
                "priority": str(st.get("priority") or "normal").lower(),
                "evictable": bool(st.get("evictable", True)),
            }
        )

    util_pct = round((eff_total / quota) * 100.0, 2)
    if util_pct > 100.0:
        status = "exceeded"
    elif util_pct >= float(warn_pct):
        status = "warning"
    else:
        status = "ok"

    return {
        "engine": eng,
        "status": status,
        "passed": status != "exceeded",
        "overhead_factor": factor,
        "quota_bytes": quota,
        "raw_total_bytes": raw_total,
        "effective_total_bytes": eff_total,
        "free_bytes": quota - eff_total,
        "utilization_pct": util_pct,
        "stores": breakdown,
    }


def simulate_eviction_policy(
    policy: str,
    capacity_bytes: int,
    events: list[dict[str, Any]],
    ttl_seconds: int = 300,
) -> dict[str, Any]:
    """Simulate LRU, LFU, or TTL cache eviction over a sequence of trace events."""
    pol = str(policy or "").strip().lower()
    if pol not in ("lru", "lfu", "ttl"):
        raise ValueError(f"Unsupported policy '{pol}' (expected lru, lfu, or ttl)")
    cap = int(capacity_bytes)
    if cap <= 0:
        raise ValueError("capacity_bytes must be positive")
    if not isinstance(events, list):
        raise ValueError("events must be a list")

    ttl = max(1, int(ttl_seconds))
    entries: dict[str, dict[str, Any]] = {}
    used = 0
    hits = 0
    misses = 0
    evictions = 0
    expired_evictions = 0
    oversized_skips = 0

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            continue
        key = str(ev.get("key") or "").strip()
        if not key:
            continue
        ts = int(ev.get("ts", idx))
        op = str(ev.get("op") or "get").strip().lower()
        size = max(1, int(ev.get("bytes", 1)))

        if pol == "ttl":
            stale_keys = [k for k, info in entries.items() if ts - info["inserted_ts"] >= ttl]
            for sk in stale_keys:
                used -= entries[sk]["bytes"]
                del entries[sk]
                evictions += 1
                expired_evictions += 1

        if key in entries:
            hits += 1
            entries[key]["last_ts"] = ts
            entries[key]["freq"] += 1
            if op == "put":
                delta = size - entries[key]["bytes"]
                if size > cap:
                    used -= entries[key]["bytes"]
                    del entries[key]
                    oversized_skips += 1
                    continue
                used += delta
                entries[key]["bytes"] = size
                entries[key]["inserted_ts"] = ts
        else:
            misses += 1
            if size > cap:
                oversized_skips += 1
                continue
            entries[key] = {"bytes": size, "last_ts": ts, "inserted_ts": ts, "freq": 1}
            used += size

        while used > cap and entries:
            if pol == "lru":
                victim = min(entries.keys(), key=lambda k: (entries[k]["last_ts"], k))
            elif pol == "lfu":
                victim = min(entries.keys(), key=lambda k: (entries[k]["freq"], entries[k]["last_ts"], k))
            else:
                victim = min(entries.keys(), key=lambda k: (entries[k]["inserted_ts"], k))
            used -= entries[victim]["bytes"]
            del entries[victim]
            evictions += 1

    total_ops = hits + misses
    hit_ratio = round((hits / total_ops), 4) if total_ops else 0.0
    return {
        "policy": pol,
        "capacity_bytes": cap,
        "used_bytes": used,
        "remaining_entries": len(entries),
        "hits": hits,
        "misses": misses,
        "hit_ratio": hit_ratio,
        "evictions": evictions,
        "expired_evictions": expired_evictions,
        "oversized_skips": oversized_skips,
    }


def validate_schema_migrations(
    current_version: int,
    target_version: int,
    migrations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate offline storage schema-version migration continuity and safety."""
    cur = int(current_version)
    tgt = int(target_version)
    if cur < 0 or tgt < 0:
        raise ValueError("Versions must be non-negative integers")
    if not isinstance(migrations, list):
        raise ValueError("migrations must be a list")

    edges: dict[int, list[int]] = {}
    findings: list[dict[str, str]] = []
    seen_pairs: set[tuple[int, int]] = set()

    for idx, mig in enumerate(migrations):
        if not isinstance(mig, dict):
            findings.append({"rule_id": "OSQ-MIG-001", "severity": "HIGH", "message": f"migrations[{idx}] must be an object."})
            continue
        fv = int(mig.get("from_version", -1))
        tv = int(mig.get("to_version", -1))
        if fv < 0 or tv < 0 or fv == tv:
            findings.append({"rule_id": "OSQ-MIG-002", "severity": "HIGH", "message": f"Invalid migration edge {fv} -> {tv}."})
            continue
        if (fv, tv) in seen_pairs:
            findings.append({"rule_id": "OSQ-MIG-003", "severity": "HIGH", "message": f"Duplicate migration edge {fv} -> {tv}."})
        seen_pairs.add((fv, tv))
        edges.setdefault(fv, []).append(tv)
        if not mig.get("idempotent", False):
            findings.append({"rule_id": "OSQ-MIG-004", "severity": "MEDIUM", "message": f"Migration {fv}->{tv} is not marked idempotent."})
        if not mig.get("has_rollback", False):
            findings.append({"rule_id": "OSQ-MIG-005", "severity": "LOW", "message": f"Migration {fv}->{tv} omits rollback/fallback plan."})

    # BFS reachability from current_version to target_version
    path: list[int] | None = None
    if cur == tgt:
        path = [cur]
    else:
        queue: list[list[int]] = [[cur]]
        visited = {cur}
        while queue:
            cur_path = queue.pop(0)
            last = cur_path[-1]
            for nxt in sorted(edges.get(last, [])):
                if nxt == tgt:
                    path = cur_path + [nxt]
                    break
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(cur_path + [nxt])
            if path is not None:
                break

    if path is None:
        findings.append({"rule_id": "OSQ-MIG-006", "severity": "HIGH", "message": f"No migration path exists from v{cur} to v{tgt}."})

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "valid": high_count == 0,
        "current_version": cur,
        "target_version": tgt,
        "migration_path": path or [],
        "step_count": (len(path) - 1) if path else -1,
        "findings": findings,
    }


def plan_quota_recovery(
    engine: str,
    stores: list[dict[str, Any]],
    target_free_pct: float = 30.0,
    quota_bytes_override: int | None = None,
) -> dict[str, Any]:
    """Generate ordered cleanup actions to bring storage back under target threshold."""
    audit = audit_storage_quota(engine, stores, quota_bytes_override=quota_bytes_override)
    quota = audit["quota_bytes"]
    target_used = int(round(quota * (1.0 - max(5.0, min(80.0, float(target_free_pct))) / 100.0)))
    need_reclaim = max(0, audit["effective_total_bytes"] - target_used)

    prio_rank = {"low": 0, "normal": 1, "high": 2, "critical": 3}
    candidates = [s for s in audit["stores"] if s["evictable"]]
    candidates.sort(key=lambda s: (prio_rank.get(s["priority"], 1), -s["effective_bytes"]))

    steps: list[dict[str, Any]] = []
    reclaimed = 0
    for st in candidates:
        if reclaimed >= need_reclaim:
            break
        reclaimed += st["effective_bytes"]
        steps.append(
            {
                "store": st["name"],
                "priority": st["priority"],
                "action": f"evict_store:{st['name']}",
                "reclaim_effective_bytes": st["effective_bytes"],
            }
        )

    return {
        "engine": engine,
        "recovery_needed": need_reclaim > 0,
        "bytes_to_reclaim": need_reclaim,
        "reclaimed_bytes": reclaimed,
        "sufficient": reclaimed >= need_reclaim,
        "projected_used_bytes": max(0, audit["effective_total_bytes"] - reclaimed),
        "steps": steps,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_storage_quota":
        return audit_storage_quota(
            engine=args["engine"],
            stores=args["stores"],
            quota_bytes_override=args.get("quota_bytes_override"),
            warn_pct=args.get("warn_pct", 80.0),
        )
    if name == "simulate_eviction_policy":
        return simulate_eviction_policy(
            policy=args["policy"],
            capacity_bytes=args["capacity_bytes"],
            events=args["events"],
            ttl_seconds=args.get("ttl_seconds", 300),
        )
    if name == "validate_schema_migrations":
        return validate_schema_migrations(
            current_version=args["current_version"],
            target_version=args["target_version"],
            migrations=args["migrations"],
        )
    if name == "plan_quota_recovery":
        return plan_quota_recovery(
            engine=args["engine"],
            stores=args["stores"],
            target_free_pct=args.get("target_free_pct", 30.0),
            quota_bytes_override=args.get("quota_bytes_override"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Client LocalStorage/IndexedDB Quota Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
