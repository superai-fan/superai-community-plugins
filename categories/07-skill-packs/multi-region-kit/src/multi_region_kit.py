"""Offline multi-region active-active and active-passive review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-multi-region-kit"

_TOPOLOGIES = {"active_active", "active_passive", "warm_standby", "pilot_light"}
_CONFLICT_POLICIES = {"crdt", "lww_with_vector_clock", "home_region_write", "strong_consensus"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_data_residency",
        "description": "Audit primary, replica, and backup regions against data residency rules.",
        "input_schema": {
            "type": "object",
            "properties": {
                "datasets": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["datasets"],
        },
    },
    {
        "name": "evaluate_replication_quorum",
        "description": "Evaluate replication lag vs RPO, witness quorum, fencing, and conflict policy.",
        "input_schema": {
            "type": "object",
            "properties": {
                "topology": {"type": "string"},
                "region_count": {"type": "integer"},
                "has_witness_arbiter": {"type": "boolean"},
                "replication_lag_sec": {"type": "number"},
                "rpo_target_sec": {"type": "number"},
                "fencing_enabled": {"type": "boolean"},
                "conflict_policy": {"type": "string"},
            },
            "required": ["topology", "region_count"],
        },
    },
    {
        "name": "audit_dns_failover",
        "description": "Audit DNS failover TTL, health checks, probe locations, and drill freshness.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dns_ttl_sec": {"type": "integer"},
                "health_check_interval_sec": {"type": "integer"},
                "multi_region_probes": {"type": "boolean"},
                "automated_failover": {"type": "boolean"},
                "days_since_last_drill": {"type": "integer"},
                "max_drill_age_days": {"type": "integer"},
            },
            "required": ["dns_ttl_sec"],
        },
    },
    {
        "name": "estimate_multiregion_cost",
        "description": "Estimate monthly multi-region compute, storage, and replication egress costs.",
        "input_schema": {
            "type": "object",
            "properties": {
                "base_monthly_compute": {"type": "number"},
                "base_monthly_storage": {"type": "number"},
                "topology": {"type": "string"},
                "region_count": {"type": "integer"},
                "replication_gb_per_month": {"type": "number"},
                "egress_cost_per_gb": {"type": "number"},
                "currency": {"type": "string"},
            },
            "required": ["base_monthly_compute", "base_monthly_storage", "topology", "region_count"],
        },
    },
    {
        "name": "render_multiregion_review",
        "description": "Render a Markdown multi-region architecture review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "system_name": {"type": "string"},
                "datasets": {"type": "array", "items": {"type": "object"}},
                "replication": {"type": "object"},
                "dns": {"type": "object"},
                "cost": {"type": "object"},
            },
            "required": ["system_name"],
        },
    },
]


def _audit_data_residency(args: dict[str, Any]) -> dict[str, Any]:
    datasets = args.get("datasets")
    if not isinstance(datasets, list) or not datasets:
        raise ValueError("datasets must be a non-empty list")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for ds in datasets:
        if not isinstance(ds, dict) or not ds.get("name"):
            raise ValueError("each dataset requires a name")
        name = str(ds["name"]).strip()
        allowed = {str(r).strip().lower() for r in ds.get("allowed_regions", []) if str(r).strip()}
        primary = str(ds.get("primary_region", "")).strip().lower()
        replicas = [str(r).strip().lower() for r in ds.get("replica_regions", []) if str(r).strip()]
        backups = [str(r).strip().lower() for r in ds.get("backup_regions", []) if str(r).strip()]
        regulated = bool(ds.get("regulated", True))

        violations: list[str] = []
        if not allowed:
            warnings.append(f"Dataset '{name}' specifies no allowed_regions constraint.")
        else:
            all_used = ([primary] if primary else []) + replicas + backups
            disallowed = sorted({r for r in all_used if r not in allowed})
            if disallowed:
                violations.extend(disallowed)
                msg = f"Dataset '{name}' uses disallowed region(s): {', '.join(disallowed)}."
                if regulated:
                    blockers.append(msg)
                else:
                    warnings.append(msg)
        if not replicas and not backups:
            warnings.append(f"Dataset '{name}' has no secondary replica or cross-region backup.")

        details.append({"name": name, "primary_region": primary, "disallowed_regions": violations, "regulated": regulated})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_datasets": len(datasets),
        "compliant_datasets": sum(1 for d in details if not d["disallowed_regions"]),
        "blockers": blockers,
        "warnings": warnings,
        "datasets": details,
    }


def _evaluate_replication_quorum(args: dict[str, Any]) -> dict[str, Any]:
    topology = str(args.get("topology", "")).strip().lower()
    if topology not in _TOPOLOGIES:
        raise ValueError(f"topology must be one of {sorted(_TOPOLOGIES)}")
    region_count = int(args.get("region_count", 0))
    if region_count < 2:
        raise ValueError("region_count must be >= 2 for multi-region review")
    has_witness = bool(args.get("has_witness_arbiter", False))
    lag_sec = float(args.get("replication_lag_sec", 0.0))
    rpo_sec = float(args.get("rpo_target_sec", 60.0))
    fencing = bool(args.get("fencing_enabled", False))
    conflict = str(args.get("conflict_policy", "")).strip().lower()

    if lag_sec < 0 or rpo_sec <= 0:
        raise ValueError("replication_lag_sec must be non-negative and rpo_target_sec positive")

    effective_voters = region_count + (1 if has_witness else 0)
    odd_quorum = (effective_voters % 2) == 1
    blockers: list[str] = []
    warnings: list[str] = []

    if topology == "active_active":
        if not odd_quorum:
            blockers.append(f"Active-active with {region_count} regions and witness={has_witness} has even voters ({effective_voters}); split-brain risk.")
        if not fencing:
            blockers.append("Active-active topology requires fencing tokens to prevent dual-primary writes.")
        if conflict not in _CONFLICT_POLICIES:
            warnings.append(f"Specify conflict_policy from {sorted(_CONFLICT_POLICIES)}.")
    elif not fencing:
        warnings.append("Enable fencing tokens/lease checks to guard against stale primary writes on failback.")

    if lag_sec > rpo_sec:
        blockers.append(f"Replication lag ({lag_sec}s) exceeds committed RPO ({rpo_sec}s).")
    elif lag_sec > rpo_sec * 0.75:
        warnings.append(f"Replication lag ({lag_sec}s) consumes >75% of RPO budget ({rpo_sec}s).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "topology": topology,
        "effective_voters": effective_voters,
        "odd_quorum": odd_quorum,
        "replication_lag_sec": lag_sec,
        "rpo_target_sec": rpo_sec,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_dns_failover(args: dict[str, Any]) -> dict[str, Any]:
    ttl = int(args.get("dns_ttl_sec", 0))
    if ttl <= 0:
        raise ValueError("dns_ttl_sec must be positive")
    interval = int(args.get("health_check_interval_sec", 30))
    multi_probes = bool(args.get("multi_region_probes", False))
    automated = bool(args.get("automated_failover", False))
    drill_age = int(args.get("days_since_last_drill", 999))
    max_drill = int(args.get("max_drill_age_days", 180))

    blockers: list[str] = []
    warnings: list[str] = []
    if ttl > 300:
        blockers.append(f"DNS TTL ({ttl}s) is too high for rapid regional failover (recommended <= 60s).")
    elif ttl > 60:
        warnings.append(f"DNS TTL ({ttl}s) slows client failover; consider lowering to 30-60s.")
    if interval <= 0 or interval > 60:
        warnings.append(f"Health-check interval ({interval}s) should be within 10-30s.")
    if automated and not multi_probes:
        blockers.append("Automated DNS failover requires multi-region health probes to prevent false positives.")
    if drill_age > max_drill:
        warnings.append(f"Last failover drill was {drill_age}d ago (policy max: {max_drill}d).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "dns_ttl_sec": ttl,
        "health_check_interval_sec": interval,
        "automated_failover": automated,
        "days_since_last_drill": drill_age,
        "blockers": blockers,
        "warnings": warnings,
    }


def _estimate_multiregion_cost(args: dict[str, Any]) -> dict[str, Any]:
    base_comp = float(args.get("base_monthly_compute", -1))
    base_stor = float(args.get("base_monthly_storage", -1))
    topology = str(args.get("topology", "active_passive")).strip().lower()
    region_count = int(args.get("region_count", 2))
    rep_gb = float(args.get("replication_gb_per_month", 0.0))
    egress_rate = float(args.get("egress_cost_per_gb", 0.02))
    currency = str(args.get("currency", "USD")).strip().upper() or "USD"

    if base_comp < 0 or base_stor < 0 or region_count < 2 or rep_gb < 0 or egress_rate < 0:
        raise ValueError("invalid cost parameters")
    if topology not in _TOPOLOGIES:
        raise ValueError(f"topology must be one of {sorted(_TOPOLOGIES)}")

    standby_factor = {
        "active_active": 1.0,
        "active_passive": 0.75,
        "warm_standby": 0.4,
        "pilot_light": 0.15,
    }[topology]

    extra_regions = region_count - 1
    total_compute = base_comp * (1.0 + extra_regions * standby_factor)
    total_storage = base_stor * region_count
    egress_cost = rep_gb * egress_rate * extra_regions
    baseline = base_comp + base_stor
    total = total_compute + total_storage + egress_cost
    uplift_pct = round(((total - baseline) / baseline) * 100.0, 1) if baseline > 0 else 0.0

    return {
        "currency": currency,
        "topology": topology,
        "region_count": region_count,
        "single_region_baseline": round(baseline, 2),
        "projected_monthly_compute": round(total_compute, 2),
        "projected_monthly_storage": round(total_storage, 2),
        "projected_monthly_egress": round(egress_cost, 2),
        "projected_monthly_total": round(total, 2),
        "uplift_pct": uplift_pct,
    }


def _render_multiregion_review(args: dict[str, Any]) -> dict[str, Any]:
    system_name = str(args.get("system_name", "")).strip()
    if not system_name:
        raise ValueError("system_name is required")

    sections: list[str] = [f"# Multi-Region Architecture Review: {system_name}", ""]
    statuses: list[str] = []

    if args.get("datasets"):
        r = _audit_data_residency({"datasets": args["datasets"]})
        statuses.append(r["status"])
        sections.extend(["## 1. Data Residency", f"- Status: **{r['status']}** (`{r['compliant_datasets']}/{r['total_datasets']}` compliant)", ""])
    if isinstance(args.get("replication"), dict):
        r = _evaluate_replication_quorum(args["replication"])
        statuses.append(r["status"])
        sections.extend(["## 2. Replication & Quorum", f"- Status: **{r['status']}** (topology `{r['topology']}`, voters `{r['effective_voters']}`, lag `{r['replication_lag_sec']}s` vs RPO `{r['rpo_target_sec']}s`)", ""])
    if isinstance(args.get("dns"), dict):
        r = _audit_dns_failover(args["dns"])
        statuses.append(r["status"])
        sections.extend(["## 3. DNS Failover", f"- Status: **{r['status']}** (TTL `{r['dns_ttl_sec']}s`, drill age `{r['days_since_last_drill']}d`)", ""])
    if isinstance(args.get("cost"), dict):
        c = _estimate_multiregion_cost(args["cost"])
        sections.extend(["## 4. Cost Matrix", f"- Projected Monthly Total: `{c['currency']} {c['projected_monthly_total']}` (+`{c['uplift_pct']}%` vs baseline `{c['single_region_baseline']}`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "system_name": system_name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_data_residency": _audit_data_residency,
    "evaluate_replication_quorum": _evaluate_replication_quorum,
    "audit_dns_failover": _audit_dns_failover,
    "estimate_multiregion_cost": _estimate_multiregion_cost,
    "render_multiregion_review": _render_multiregion_review,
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
    parser = argparse.ArgumentParser(prog="multi-region-kit")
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
