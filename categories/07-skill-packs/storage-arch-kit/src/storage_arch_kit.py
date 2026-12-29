"""Offline object, block, and database storage architecture review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-storage-arch-kit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_lifecycle_tiering",
        "description": "Audit hot/warm/archive lifecycle transitions, expiry, and multipart cleanup.",
        "input_schema": {
            "type": "object",
            "properties": {
                "has_warm_transition": {"type": "boolean"},
                "has_archive_transition": {"type": "boolean"},
                "has_expiry_policy": {"type": "boolean"},
                "abort_incomplete_multipart": {"type": "boolean"},
                "noncurrent_version_expiry_days": {"type": "integer"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_durability_security",
        "description": "Audit public-access blocks, encryption, versioning, replication, and snapshots.",
        "input_schema": {
            "type": "object",
            "properties": {
                "public_access_blocked": {"type": "boolean"},
                "public_static_approved": {"type": "boolean"},
                "encrypted_at_rest": {"type": "boolean"},
                "versioning_enabled": {"type": "boolean"},
                "multi_az_durable": {"type": "boolean"},
                "cross_region_replication": {"type": "boolean"},
                "snapshots_automated": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_prefix_skew",
        "description": "Audit object key prefixes for monotonic hotspots and peak ops/sec ceilings.",
        "input_schema": {
            "type": "object",
            "properties": {
                "prefixes": {"type": "array", "items": {"type": "object"}},
                "max_ops_per_prefix": {"type": "integer"},
            },
            "required": ["prefixes"],
        },
    },
    {
        "name": "estimate_storage_egress_cost",
        "description": "Estimate monthly storage and egress costs across hot, warm, and archive tiers.",
        "input_schema": {
            "type": "object",
            "properties": {
                "hot_tb": {"type": "number"},
                "warm_tb": {"type": "number"},
                "archive_tb": {"type": "number"},
                "egress_gb": {"type": "number"},
                "hot_rate_tb": {"type": "number"},
                "warm_rate_tb": {"type": "number"},
                "archive_rate_tb": {"type": "number"},
                "egress_rate_gb": {"type": "number"},
                "currency": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "render_storage_review",
        "description": "Render a Markdown storage architecture review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "store_name": {"type": "string"},
                "lifecycle": {"type": "object"},
                "durability": {"type": "object"},
                "prefixes": {"type": "array", "items": {"type": "object"}},
                "cost": {"type": "object"},
            },
            "required": ["store_name"],
        },
    },
]


def _audit_lifecycle_tiering(args: dict[str, Any]) -> dict[str, Any]:
    warm = bool(args.get("has_warm_transition", False))
    arch = bool(args.get("has_archive_transition", False))
    expiry = bool(args.get("has_expiry_policy", False))
    abort_mp = bool(args.get("abort_incomplete_multipart", False))
    nc_days = int(args.get("noncurrent_version_expiry_days", 0))

    warnings: list[str] = []
    if not abort_mp:
        warnings.append("Enable abort_incomplete_multipart (e.g., 7d) to eliminate orphaned upload chunks.")
    if not warm:
        warnings.append("Configure transition to infrequent/warm storage for aging objects.")
    if not arch:
        warnings.append("Evaluate archive tiering for cold compliance or historical data.")
    if not expiry:
        warnings.append("Define an explicit expiration policy unless indefinite retention is required.")
    if nc_days <= 0:
        warnings.append("Expire noncurrent object versions on a bounded schedule.")

    status = "CONDITIONAL" if warnings else "READY"
    return {"status": status, "noncurrent_version_expiry_days": nc_days, "warnings": warnings}


def _audit_durability_security(args: dict[str, Any]) -> dict[str, Any]:
    pub_block = bool(args.get("public_access_blocked", False))
    pub_ok = bool(args.get("public_static_approved", False))
    enc = bool(args.get("encrypted_at_rest", False))
    ver = bool(args.get("versioning_enabled", False))
    multi_az = bool(args.get("multi_az_durable", False))
    crr = bool(args.get("cross_region_replication", False))
    snaps = bool(args.get("snapshots_automated", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not pub_block and not pub_ok:
        blockers.append("Block public bucket/container access unless explicitly approved for public static assets.")
    if not enc:
        blockers.append("Enable encryption at rest for all storage volumes and buckets.")
    if not multi_az:
        blockers.append("Require multi-AZ durability for production primary storage.")
    if not ver:
        warnings.append("Enable object versioning to protect against accidental overwrites/deletes.")
    if not snaps:
        warnings.append("Automate recurring snapshots for block/database volumes.")
    if not crr:
        warnings.append("Evaluate cross-region replication for tier-0 disaster recovery.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _audit_prefix_skew(args: dict[str, Any]) -> dict[str, Any]:
    prefixes = args.get("prefixes")
    if not isinstance(prefixes, list) or not prefixes:
        raise ValueError("prefixes must be a non-empty list")
    max_ops = int(args.get("max_ops_per_prefix", 3500))
    if max_ops <= 0:
        raise ValueError("max_ops_per_prefix must be positive")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for item in prefixes:
        if not isinstance(item, dict) or not item.get("prefix"):
            raise ValueError("each prefix requires a prefix string")
        pfx = str(item["prefix"]).strip()
        peak_ops = int(item.get("peak_ops_per_sec", 0))
        monotonic = bool(item.get("monotonic_key", False))
        hashed = bool(item.get("hash_prefixed", False))

        issues: list[str] = []
        if peak_ops > max_ops:
            issues.append("exceeds_prefix_ops_limit")
            blockers.append(f"Prefix '{pfx}' peak ({peak_ops} ops/s) exceeds safe ceiling ({max_ops} ops/s).")
        if monotonic and not hashed and peak_ops >= 500:
            issues.append("monotonic_hotspot_risk")
            warnings.append(f"Prefix '{pfx}' uses monotonic keys at {peak_ops} ops/s; prepend hash shards.")
        details.append({"prefix": pfx, "peak_ops_per_sec": peak_ops, "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "total_prefixes": len(prefixes), "blockers": blockers, "warnings": warnings, "prefixes": details}


def _estimate_storage_egress_cost(args: dict[str, Any]) -> dict[str, Any]:
    hot = float(args.get("hot_tb", 0.0))
    warm = float(args.get("warm_tb", 0.0))
    arch = float(args.get("archive_tb", 0.0))
    egress_gb = float(args.get("egress_gb", 0.0))
    r_hot = float(args.get("hot_rate_tb", 23.0))
    r_warm = float(args.get("warm_rate_tb", 12.5))
    r_arch = float(args.get("archive_rate_tb", 4.0))
    r_eg = float(args.get("egress_rate_gb", 0.09))
    ccy = str(args.get("currency", "USD")).strip().upper() or "USD"

    if any(v < 0 for v in (hot, warm, arch, egress_gb, r_hot, r_warm, r_arch, r_eg)):
        raise ValueError("storage quantities and rates must be non-negative")

    storage_cost = hot * r_hot + warm * r_warm + arch * r_arch
    egress_cost = egress_gb * r_eg
    total = storage_cost + egress_cost
    return {
        "currency": ccy,
        "total_tb": round(hot + warm + arch, 2),
        "monthly_storage_cost": round(storage_cost, 2),
        "monthly_egress_cost": round(egress_cost, 2),
        "monthly_total_cost": round(total, 2),
        "egress_share_pct": round((egress_cost / total) * 100.0, 1) if total > 0 else 0.0,
    }


def _render_storage_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("store_name", "")).strip()
    if not name:
        raise ValueError("store_name is required")

    sections: list[str] = [f"# Storage Architecture Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("lifecycle"), dict):
        r = _audit_lifecycle_tiering(args["lifecycle"])
        statuses.append(r["status"])
        sections.extend(["## 1. Lifecycle & Tiering", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("durability"), dict):
        r = _audit_durability_security(args["durability"])
        statuses.append(r["status"])
        sections.extend(["## 2. Durability & Security", f"- Status: **{r['status']}**", ""])
    if args.get("prefixes"):
        r = _audit_prefix_skew({"prefixes": args["prefixes"]})
        statuses.append(r["status"])
        sections.extend(["## 3. Hot-Prefix Skew", f"- Status: **{r['status']}** (`{r['total_prefixes']}` prefixes)", ""])
    if isinstance(args.get("cost"), dict):
        c = _estimate_storage_egress_cost(args["cost"])
        sections.extend(["## 4. Storage & Egress Cost", f"- Monthly Total: `{c['currency']} {c['monthly_total_cost']}` (egress `{c['egress_share_pct']}%`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "store_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_lifecycle_tiering": _audit_lifecycle_tiering,
    "audit_durability_security": _audit_durability_security,
    "audit_prefix_skew": _audit_prefix_skew,
    "estimate_storage_egress_cost": _estimate_storage_egress_cost,
    "render_storage_review": _render_storage_review,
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
    parser = argparse.ArgumentParser(prog="storage-arch-kit")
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
