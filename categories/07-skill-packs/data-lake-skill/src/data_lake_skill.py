"""Offline lakehouse and data-lake table design review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-data-lake-skill"

_ZONES = ("bronze", "silver", "gold")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_medallion_zones",
        "description": "Audit Bronze/Silver/Gold zone hygiene, schema enforcement, and deduplication.",
        "input_schema": {
            "type": "object",
            "properties": {
                "zones": {"type": "object"},
            },
            "required": ["zones"],
        },
    },
    {
        "name": "audit_file_sizing_compaction",
        "description": "Audit average file size, small-file ratio, compaction jobs, and clustering keys.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tables": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tables"],
        },
    },
    {
        "name": "audit_retention_and_pii",
        "description": "Audit time-travel retention, orphan cleanup, PII tagging, and deletion paths.",
        "input_schema": {
            "type": "object",
            "properties": {
                "time_travel_days": {"type": "integer"},
                "max_time_travel_days": {"type": "integer"},
                "orphan_vacuum_scheduled": {"type": "boolean"},
                "contains_pii": {"type": "boolean"},
                "pii_columns_tagged": {"type": "boolean"},
                "gold_pii_masked": {"type": "boolean"},
                "deletion_supported": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "estimate_storage_cost",
        "description": "Estimate monthly lakehouse storage costs across active, snapshot, and archive tiers.",
        "input_schema": {
            "type": "object",
            "properties": {
                "active_tb": {"type": "number"},
                "snapshot_overhead_pct": {"type": "number"},
                "archive_tb": {"type": "number"},
                "hot_rate_per_tb": {"type": "number"},
                "archive_rate_per_tb": {"type": "number"},
                "currency": {"type": "string"},
            },
            "required": ["active_tb"],
        },
    },
    {
        "name": "render_lakehouse_review",
        "description": "Render a Markdown lakehouse/data-lake table design review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "lake_name": {"type": "string"},
                "zones": {"type": "object"},
                "tables": {"type": "array", "items": {"type": "object"}},
                "retention_pii": {"type": "object"},
                "cost": {"type": "object"},
            },
            "required": ["lake_name"],
        },
    },
]


def _audit_medallion_zones(args: dict[str, Any]) -> dict[str, Any]:
    zones = args.get("zones")
    if not isinstance(zones, dict):
        raise ValueError("zones must be an object with bronze/silver/gold definitions")

    blockers: list[str] = []
    warnings: list[str] = []
    present = [z for z in _ZONES if isinstance(zones.get(z), dict)]
    for z in _ZONES:
        if z not in present:
            warnings.append(f"Medallion zone '{z}' is not defined.")

    bronze = zones.get("bronze") or {}
    if isinstance(bronze, dict) and bronze:
        if not bool(bronze.get("immutable_raw", False)):
            blockers.append("Bronze zone must preserve immutable raw ingestion data.")
    silver = zones.get("silver") or {}
    if isinstance(silver, dict) and silver:
        if not bool(silver.get("schema_enforced", False)):
            blockers.append("Silver zone must enforce table schemas.")
        if not bool(silver.get("deduplicated", False)):
            warnings.append("Silver zone should deduplicate records before downstream aggregation.")
    gold = zones.get("gold") or {}
    if isinstance(gold, dict) and gold:
        if not str(gold.get("owner", "")).strip():
            warnings.append("Gold zone should specify a named business/data owner.")
        if not bool(gold.get("documented_metrics", False)):
            warnings.append("Gold zone should document curated metric definitions.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "zones_present": present,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_file_sizing_compaction(args: dict[str, Any]) -> dict[str, Any]:
    tables = args.get("tables")
    if not isinstance(tables, list) or not tables:
        raise ValueError("tables must be a non-empty list")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for tbl in tables:
        if not isinstance(tbl, dict) or not tbl.get("name"):
            raise ValueError("each table requires a name")
        name = str(tbl["name"]).strip()
        avg_mb = float(tbl.get("avg_file_mb", 0.0))
        small_pct = float(tbl.get("small_file_ratio_pct", 0.0))
        compaction = bool(tbl.get("compaction_scheduled", False))
        cluster_keys = list(tbl.get("clustering_keys", []))

        issues: list[str] = []
        if avg_mb <= 0:
            issues.append("unknown_file_size")
            warnings.append(f"Table '{name}' has no avg_file_mb metric.")
        elif avg_mb < 32.0:
            issues.append("severe_small_files")
            blockers.append(f"Table '{name}' avg_file_mb ({avg_mb}MB) is critically small (< 32MB).")
        elif avg_mb < 128.0:
            issues.append("small_files")
            warnings.append(f"Table '{name}' avg_file_mb ({avg_mb}MB) below optimal 128-512MB target.")
        elif avg_mb > 1024.0:
            issues.append("oversized_files")
            warnings.append(f"Table '{name}' avg_file_mb ({avg_mb}MB) > 1GB; may reduce scan parallelism.")

        if small_pct > 25.0:
            issues.append("high_small_file_ratio")
            warnings.append(f"Table '{name}' small_file_ratio ({small_pct}%) > 25%.")
        if not compaction:
            issues.append("missing_compaction")
            warnings.append(f"Table '{name}' has no scheduled compaction/OPTIMIZE job.")
        if not cluster_keys:
            issues.append("missing_clustering_keys")
            warnings.append(f"Table '{name}' defines no Z-order/clustering keys.")

        details.append({"name": name, "avg_file_mb": avg_mb, "small_file_ratio_pct": small_pct, "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_tables": len(tables),
        "blockers": blockers,
        "warnings": warnings,
        "tables": details,
    }


def _audit_retention_and_pii(args: dict[str, Any]) -> dict[str, Any]:
    tt_days = int(args.get("time_travel_days", 7))
    max_tt = int(args.get("max_time_travel_days", 30))
    vacuum = bool(args.get("orphan_vacuum_scheduled", False))
    contains_pii = bool(args.get("contains_pii", False))
    pii_tagged = bool(args.get("pii_columns_tagged", False))
    gold_masked = bool(args.get("gold_pii_masked", False))
    del_ok = bool(args.get("deletion_supported", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if tt_days <= 0 or tt_days > max_tt:
        warnings.append(f"Time-travel retention ({tt_days}d) should be within (0, {max_tt}d] to bound snapshot costs.")
    if not vacuum:
        warnings.append("Schedule orphan-file vacuuming to reclaim unreferenced storage.")
    if contains_pii:
        if not pii_tagged:
            blockers.append("PII tables must tag sensitive columns in the catalog.")
        if not gold_masked:
            blockers.append("Gold-layer consumption tables must mask or restrict PII columns.")
        if not del_ok:
            blockers.append("PII tables must support row-level deletion/erasure workflows.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "time_travel_days": tt_days, "contains_pii": contains_pii, "blockers": blockers, "warnings": warnings}


def _estimate_storage_cost(args: dict[str, Any]) -> dict[str, Any]:
    active_tb = float(args.get("active_tb", -1))
    snap_pct = float(args.get("snapshot_overhead_pct", 20.0))
    archive_tb = float(args.get("archive_tb", 0.0))
    hot_rate = float(args.get("hot_rate_per_tb", 23.0))
    arch_rate = float(args.get("archive_rate_per_tb", 4.0))
    currency = str(args.get("currency", "USD")).strip().upper() or "USD"

    if active_tb < 0 or snap_pct < 0 or archive_tb < 0 or hot_rate < 0 or arch_rate < 0:
        raise ValueError("storage quantities and rates must be non-negative")

    snap_tb = active_tb * (snap_pct / 100.0)
    hot_cost = (active_tb + snap_tb) * hot_rate
    arch_cost = archive_tb * arch_rate
    total = hot_cost + arch_cost
    return {
        "currency": currency,
        "active_tb": round(active_tb, 2),
        "snapshot_tb": round(snap_tb, 2),
        "archive_tb": round(archive_tb, 2),
        "monthly_hot_cost": round(hot_cost, 2),
        "monthly_archive_cost": round(arch_cost, 2),
        "monthly_total_cost": round(total, 2),
    }


def _render_lakehouse_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("lake_name", "")).strip()
    if not name:
        raise ValueError("lake_name is required")

    sections: list[str] = [f"# Lakehouse & Data-Lake Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("zones"), dict):
        r = _audit_medallion_zones({"zones": args["zones"]})
        statuses.append(r["status"])
        sections.extend(["## 1. Medallion Zones", f"- Status: **{r['status']}** (`{', '.join(r['zones_present'])}`)", ""])
    if args.get("tables"):
        r = _audit_file_sizing_compaction({"tables": args["tables"]})
        statuses.append(r["status"])
        sections.extend(["## 2. File Sizing & Compaction", f"- Status: **{r['status']}** (`{r['total_tables']}` tables)", ""])
    if isinstance(args.get("retention_pii"), dict):
        r = _audit_retention_and_pii(args["retention_pii"])
        statuses.append(r["status"])
        sections.extend(["## 3. Retention & PII Governance", f"- Status: **{r['status']}** (time-travel `{r['time_travel_days']}d`)", ""])
    if isinstance(args.get("cost"), dict):
        c = _estimate_storage_cost(args["cost"])
        sections.extend(["## 4. Storage Cost Estimate", f"- Monthly Total: `{c['currency']} {c['monthly_total_cost']}` (active `{c['active_tb']}TB`, snapshot `{c['snapshot_tb']}TB`, archive `{c['archive_tb']}TB`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "lake_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_medallion_zones": _audit_medallion_zones,
    "audit_file_sizing_compaction": _audit_file_sizing_compaction,
    "audit_retention_and_pii": _audit_retention_and_pii,
    "estimate_storage_cost": _estimate_storage_cost,
    "render_lakehouse_review": _render_lakehouse_review,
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
    parser = argparse.ArgumentParser(prog="data-lake-skill")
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
