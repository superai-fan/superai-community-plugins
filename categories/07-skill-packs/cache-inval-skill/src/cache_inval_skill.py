"""Offline distributed caching architecture and invalidation review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-cache-inval-skill"

_VALID_PATTERNS = {"cache_aside", "write_through", "write_behind", "read_through"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cache_pattern",
        "description": "Audit cache pattern suitability against consistency and durability constraints.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string"},
                "loss_tolerant": {"type": "boolean"},
                "strong_consistency_needed": {"type": "boolean"},
                "deletes_on_write": {"type": "boolean"},
                "durable_write_queue": {"type": "boolean"},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "audit_herd_and_negative",
        "description": "Audit thundering-herd locks, probabilistic refresh, and negative-cache TTL.",
        "input_schema": {
            "type": "object",
            "properties": {
                "singleflight_or_lock": {"type": "boolean"},
                "lock_lease_sec": {"type": "number"},
                "probabilistic_early_refresh": {"type": "boolean"},
                "negative_caching": {"type": "boolean"},
                "negative_ttl_sec": {"type": "integer"},
                "bloom_filter": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_key_versioning_ttl",
        "description": "Audit cache key version tags, tenant scoping, TTL bounds, and jitter.",
        "input_schema": {
            "type": "object",
            "properties": {
                "keys": {"type": "array", "items": {"type": "object"}},
                "min_jitter_pct": {"type": "number"},
            },
            "required": ["keys"],
        },
    },
    {
        "name": "compute_cache_sizing",
        "description": "Estimate total cache memory footprint including overhead and headroom.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entry_count": {"type": "integer"},
                "avg_key_bytes": {"type": "integer"},
                "avg_value_bytes": {"type": "integer"},
                "metadata_overhead_bytes": {"type": "integer"},
                "headroom_factor": {"type": "number"},
            },
            "required": ["entry_count", "avg_value_bytes"],
        },
    },
    {
        "name": "render_cache_review",
        "description": "Render a Markdown distributed caching architecture review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "service_name": {"type": "string"},
                "pattern_cfg": {"type": "object"},
                "herd_cfg": {"type": "object"},
                "keys": {"type": "array", "items": {"type": "object"}},
                "sizing": {"type": "object"},
            },
            "required": ["service_name"],
        },
    },
]


def _audit_cache_pattern(args: dict[str, Any]) -> dict[str, Any]:
    pattern = str(args.get("pattern", "")).strip().lower()
    if pattern not in _VALID_PATTERNS:
        raise ValueError(f"pattern must be one of {sorted(_VALID_PATTERNS)}")
    loss_ok = bool(args.get("loss_tolerant", False))
    strong = bool(args.get("strong_consistency_needed", False))
    deletes = bool(args.get("deletes_on_write", True))
    durable_q = bool(args.get("durable_write_queue", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if pattern == "write_behind" and not loss_ok and not durable_q:
        blockers.append("write_behind risks losing writes for non-loss-tolerant data without a durable queue.")
    if pattern == "cache_aside" and not deletes:
        warnings.append("Prefer deleting cache keys on write (invalidate) rather than overwriting to avoid race staleness.")
    if pattern == "cache_aside" and strong:
        warnings.append("cache_aside is eventually consistent; use write_through or versioned reads for strong consistency.")
    if pattern == "write_through" and strong:
        warnings.append("Ensure DB write and cache update handle partial failure with fallback invalidation.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "pattern": pattern,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_herd_and_negative(args: dict[str, Any]) -> dict[str, Any]:
    lock = bool(args.get("singleflight_or_lock", False))
    lease_sec = float(args.get("lock_lease_sec", 0.0))
    early_ref = bool(args.get("probabilistic_early_refresh", False))
    neg = bool(args.get("negative_caching", False))
    neg_ttl = int(args.get("negative_ttl_sec", 0))
    bloom = bool(args.get("bloom_filter", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not lock and not early_ref:
        blockers.append("Enable singleflight/mutex locking or probabilistic early refresh to prevent thundering herd.")
    if lock and (lease_sec <= 0 or lease_sec > 30):
        warnings.append(f"Distributed rebuild lock lease ({lease_sec}s) should be bounded within 1-30s.")
    if not neg and not bloom:
        blockers.append("Enable short negative caching or a Bloom filter to stop missing-key DB penetration.")
    if neg and (neg_ttl <= 0 or neg_ttl > 300):
        warnings.append(f"Negative cache TTL ({neg_ttl}s) should be short (30-120s) to recover quickly when records appear.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "singleflight_or_lock": lock,
        "negative_caching": neg,
        "bloom_filter": bloom,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_key_versioning_ttl(args: dict[str, Any]) -> dict[str, Any]:
    keys = args.get("keys")
    if not isinstance(keys, list) or not keys:
        raise ValueError("keys must be a non-empty list")
    min_jitter = float(args.get("min_jitter_pct", 10.0))

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for item in keys:
        if not isinstance(item, dict) or not item.get("pattern"):
            raise ValueError("each key entry requires a pattern")
        kpat = str(item["pattern"]).strip()
        ttl = int(item.get("ttl_sec", 0))
        jitter = float(item.get("jitter_pct", 0.0))
        tenant_scoped = bool(item.get("tenant_scoped", True))
        versioned = bool(item.get("has_version_tag", False))

        issues: list[str] = []
        if ttl <= 0:
            issues.append("missing_or_unbounded_ttl")
            blockers.append(f"Key '{kpat}' must set a positive bounded ttl_sec.")
        if not tenant_scoped:
            issues.append("missing_tenant_scope")
            blockers.append(f"Key '{kpat}' lacks tenant scoping (cross-tenant leak risk).")
        if not versioned:
            issues.append("missing_version_tag")
            warnings.append(f"Key '{kpat}' should embed a schema version tag (e.g., v1/v2) for safe rollouts.")
        if jitter < min_jitter:
            issues.append("low_ttl_jitter")
            warnings.append(f"Key '{kpat}' jitter ({jitter}%) is below {min_jitter}% avalanche floor.")

        details.append({"pattern": kpat, "ttl_sec": ttl, "jitter_pct": jitter, "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_keys": len(keys),
        "blockers": blockers,
        "warnings": warnings,
        "keys": details,
    }


def _compute_cache_sizing(args: dict[str, Any]) -> dict[str, Any]:
    count = int(args.get("entry_count", 0))
    key_b = int(args.get("avg_key_bytes", 48))
    val_b = int(args.get("avg_value_bytes", 0))
    meta_b = int(args.get("metadata_overhead_bytes", 96))
    headroom = float(args.get("headroom_factor", 1.35))
    if count <= 0 or val_b <= 0 or key_b < 0 or meta_b < 0 or headroom < 1.0:
        raise ValueError("invalid cache sizing inputs")

    bytes_per_entry = key_b + val_b + meta_b
    raw_mb = (count * bytes_per_entry) / (1024.0 * 1024.0)
    recommended_mb = raw_mb * headroom
    return {
        "entry_count": count,
        "bytes_per_entry": bytes_per_entry,
        "raw_memory_mb": round(raw_mb, 2),
        "headroom_factor": headroom,
        "recommended_memory_mb": round(recommended_mb, 2),
        "recommended_memory_gb": round(recommended_mb / 1024.0, 3),
    }


def _render_cache_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("service_name", "")).strip()
    if not name:
        raise ValueError("service_name is required")

    sections: list[str] = [f"# Distributed Cache Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("pattern_cfg"), dict):
        r = _audit_cache_pattern(args["pattern_cfg"])
        statuses.append(r["status"])
        sections.extend(["## 1. Cache Pattern", f"- Status: **{r['status']}** (pattern `{r['pattern']}`)", ""])
    if isinstance(args.get("herd_cfg"), dict):
        r = _audit_herd_and_negative(args["herd_cfg"])
        statuses.append(r["status"])
        sections.extend(["## 2. Thundering Herd & Negative Caching", f"- Status: **{r['status']}**", ""])
    if args.get("keys"):
        r = _audit_key_versioning_ttl({"keys": args["keys"]})
        statuses.append(r["status"])
        sections.extend(["## 3. Key Versioning & TTL Jitter", f"- Status: **{r['status']}** (`{r['total_keys']}` key patterns)", ""])
    if isinstance(args.get("sizing"), dict):
        s = _compute_cache_sizing(args["sizing"])
        sections.extend(["## 4. Memory Sizing", f"- Raw: `{s['raw_memory_mb']} MB` | Recommended: `{s['recommended_memory_mb']} MB` (`{s['recommended_memory_gb']} GB`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "service_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_cache_pattern": _audit_cache_pattern,
    "audit_herd_and_negative": _audit_herd_and_negative,
    "audit_key_versioning_ttl": _audit_key_versioning_ttl,
    "compute_cache_sizing": _compute_cache_sizing,
    "render_cache_review": _render_cache_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="cache-inval-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
