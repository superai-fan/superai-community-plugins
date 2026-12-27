"""Offline database backup, PITR, and restore-verification review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-db-backup-skill"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_backup_policy",
        "description": "Audit backup cadence, WAL archiving, immutability, cross-region copy, and encryption.",
        "input_schema": {
            "type": "object",
            "properties": {
                "full_backup_interval_hours": {"type": "number"},
                "wal_archiving_enabled": {"type": "boolean"},
                "immutable_copy": {"type": "boolean"},
                "cross_region_copy": {"type": "boolean"},
                "encrypted_at_rest": {"type": "boolean"},
                "separate_kms_key": {"type": "boolean"},
                "retention_days": {"type": "integer"},
            },
            "required": [],
        },
    },
    {
        "name": "evaluate_rpo_rto",
        "description": "Compare measured WAL archive lag and restore time against RPO/RTO targets.",
        "input_schema": {
            "type": "object",
            "properties": {
                "rpo_target_min": {"type": "number"},
                "measured_archive_lag_min": {"type": "number"},
                "rto_target_min": {"type": "number"},
                "measured_restore_min": {"type": "number"},
            },
            "required": ["rpo_target_min", "measured_archive_lag_min", "rto_target_min", "measured_restore_min"],
        },
    },
    {
        "name": "audit_restore_drills",
        "description": "Audit restore-drill recency, checksum checks, isolated env, and smoke tests.",
        "input_schema": {
            "type": "object",
            "properties": {
                "days_since_last_drill": {"type": "integer"},
                "max_drill_age_days": {"type": "integer"},
                "checksum_verified": {"type": "boolean"},
                "isolated_restore_env": {"type": "boolean"},
                "app_smoke_test_passed": {"type": "boolean"},
                "runbook_documented": {"type": "boolean"},
            },
            "required": ["days_since_last_drill"],
        },
    },
    {
        "name": "build_backup_checklist",
        "description": "Generate a database backup & PITR checklist by engine type.",
        "input_schema": {
            "type": "object",
            "properties": {
                "engine": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "render_backup_review",
        "description": "Render a Markdown database backup & PITR review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "cluster_name": {"type": "string"},
                "policy": {"type": "object"},
                "rpo_rto": {"type": "object"},
                "drills": {"type": "object"},
            },
            "required": ["cluster_name"],
        },
    },
]


def _audit_backup_policy(args: dict[str, Any]) -> dict[str, Any]:
    interval = float(args.get("full_backup_interval_hours", 24.0))
    wal = bool(args.get("wal_archiving_enabled", False))
    immutable = bool(args.get("immutable_copy", False))
    cross_reg = bool(args.get("cross_region_copy", False))
    enc = bool(args.get("encrypted_at_rest", False))
    sep_kms = bool(args.get("separate_kms_key", False))
    ret_days = int(args.get("retention_days", 0))

    blockers: list[str] = []
    warnings: list[str] = []

    if not enc:
        blockers.append("Database backups and WAL archives must be encrypted at rest.")
    if not wal:
        blockers.append("Enable continuous WAL/binlog archiving to support Point-in-Time Recovery (PITR).")
    if not immutable:
        blockers.append("Keep at least one immutable/WORM backup copy for ransomware resilience.")
    if not cross_reg:
        warnings.append("Copy encrypted backups to a secondary region for regional disaster resilience.")
    if not sep_kms:
        warnings.append("Isolate backup KMS key permissions from primary DB admin roles.")
    if interval <= 0 or interval > 24:
        warnings.append(f"Full backup interval ({interval}h) > 24h increases PITR replay duration.")
    if ret_days < 14:
        warnings.append(f"Retention ({ret_days}d) < 14d may miss delayed corruption discovery.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "full_backup_interval_hours": interval,
        "retention_days": ret_days,
        "blockers": blockers,
        "warnings": warnings,
    }


def _evaluate_rpo_rto(args: dict[str, Any]) -> dict[str, Any]:
    rpo_t = float(args.get("rpo_target_min", 0))
    rpo_m = float(args.get("measured_archive_lag_min", -1))
    rto_t = float(args.get("rto_target_min", 0))
    rto_m = float(args.get("measured_restore_min", -1))
    if rpo_t <= 0 or rto_t <= 0 or rpo_m < 0 or rto_m < 0:
        raise ValueError("targets must be positive and measured values non-negative")

    blockers: list[str] = []
    warnings: list[str] = []

    if rpo_m > rpo_t:
        blockers.append(f"Archive lag ({rpo_m}m) breaches RPO target ({rpo_t}m).")
    elif rpo_m > rpo_t * 0.8:
        warnings.append(f"Archive lag ({rpo_m}m) consumes >80% of RPO target ({rpo_t}m).")

    if rto_m > rto_t:
        blockers.append(f"Measured restore ({rto_m}m) breaches RTO target ({rto_t}m).")
    elif rto_m > rto_t * 0.8:
        warnings.append(f"Measured restore ({rto_m}m) consumes >80% of RTO target ({rto_t}m).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "rpo_headroom_min": round(rpo_t - rpo_m, 1),
        "rto_headroom_min": round(rto_t - rto_m, 1),
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_restore_drills(args: dict[str, Any]) -> dict[str, Any]:
    age = int(args.get("days_since_last_drill", -1))
    max_age = int(args.get("max_drill_age_days", 90))
    if age < 0 or max_age <= 0:
        raise ValueError("days_since_last_drill must be >= 0 and max_drill_age_days positive")
    checksum = bool(args.get("checksum_verified", False))
    isolated = bool(args.get("isolated_restore_env", False))
    smoke = bool(args.get("app_smoke_test_passed", False))
    runbook = bool(args.get("runbook_documented", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if age > max_age:
        blockers.append(f"Last restore drill was {age}d ago (policy ceiling: {max_age}d).")
    if not isolated:
        blockers.append("Restore drills must execute inside an isolated environment (never overwrite prod).")
    if not checksum:
        warnings.append("Verify backup checksums/integrity before reporting a restore drill successful.")
    if not smoke:
        warnings.append("Run application read/query smoke tests against the restored database.")
    if not runbook:
        warnings.append("Maintain a step-by-step PITR restore runbook linked from alerts.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "days_since_last_drill": age, "blockers": blockers, "warnings": warnings}


def _build_backup_checklist(args: dict[str, Any]) -> dict[str, Any]:
    engine = str(args.get("engine", "postgres")).strip().lower()
    items = [
        {"id": "BK1", "item": "Encrypted daily base backups plus continuous transaction-log archiving."},
        {"id": "BK2", "item": "Immutable/WORM object-lock copy replicated to a second region."},
        {"id": "BK3", "item": "Separate KMS key access from primary DB admin credentials."},
        {"id": "BK4", "item": "Quarterly isolated restore drill verifying checksums, smoke queries, and RTO."},
    ]
    if engine == "postgres":
        items.append({"id": "BK5", "item": "Monitor pg_stat_archiver failed_count and alert on WAL lag."})
    elif engine == "mysql":
        items.append({"id": "BK5", "item": "Verify binlog GTID continuity across flushed backup boundaries."})
    else:
        items.append({"id": "BK5", "item": "Confirm consistent cluster-wide snapshot barrier across all shards."})
    return {"engine": engine, "total_items": len(items), "items": items}


def _render_backup_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("cluster_name", "")).strip()
    if not name:
        raise ValueError("cluster_name is required")

    sections: list[str] = [f"# Database Backup & PITR Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("policy"), dict):
        r = _audit_backup_policy(args["policy"])
        statuses.append(r["status"])
        sections.extend(["## 1. Backup Policy", f"- Status: **{r['status']}** (retention `{r['retention_days']}d`)", ""])
    if isinstance(args.get("rpo_rto"), dict):
        r = _evaluate_rpo_rto(args["rpo_rto"])
        statuses.append(r["status"])
        sections.extend(["## 2. RPO & RTO Verification", f"- Status: **{r['status']}** (RPO headroom `{r['rpo_headroom_min']}m`, RTO headroom `{r['rto_headroom_min']}m`)", ""])
    if isinstance(args.get("drills"), dict):
        r = _audit_restore_drills(args["drills"])
        statuses.append(r["status"])
        sections.extend(["## 3. Restore Drills", f"- Status: **{r['status']}** (last drill `{r['days_since_last_drill']}d` ago)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "cluster_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_backup_policy": _audit_backup_policy,
    "evaluate_rpo_rto": _evaluate_rpo_rto,
    "audit_restore_drills": _audit_restore_drills,
    "build_backup_checklist": _build_backup_checklist,
    "render_backup_review": _render_backup_review,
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
    parser = argparse.ArgumentParser(prog="db-backup-skill")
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
