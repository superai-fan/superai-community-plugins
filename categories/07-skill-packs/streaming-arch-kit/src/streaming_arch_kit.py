"""Offline event-streaming platform architecture review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-streaming-arch-kit"

_CLEANUP_POLICIES = {"delete", "compact", "compact_delete"}
_SAFE_COMPAT = {"backward", "backward_transitive", "full", "full_transitive", "forward"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_partition_and_groups",
        "description": "Audit partition counts, durability settings, and consumer-group rebalancing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "partitions": {"type": "integer"},
                "max_consumers": {"type": "integer"},
                "replication_factor": {"type": "integer"},
                "min_insync_replicas": {"type": "integer"},
                "unclean_leader_election": {"type": "boolean"},
                "assignor": {"type": "string"},
                "partition_key_cardinality": {"type": "integer"},
            },
            "required": ["partitions", "replication_factor"],
        },
    },
    {
        "name": "audit_retention_compaction",
        "description": "Audit cleanup policy, retention days, tombstones, and max message bytes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "cleanup_policy": {"type": "string"},
                "retention_days": {"type": "integer"},
                "tombstone_retention_hours": {"type": "number"},
                "max_message_kb": {"type": "number"},
                "compression_codec": {"type": "string"},
            },
            "required": ["cleanup_policy"],
        },
    },
    {
        "name": "audit_registry_and_lag",
        "description": "Audit schema registry enforcement, compatibility, lag alerts, and offsets.",
        "input_schema": {
            "type": "object",
            "properties": {
                "schema_registry_enabled": {"type": "boolean"},
                "compatibility_mode": {"type": "string"},
                "lag_alert_configured": {"type": "boolean"},
                "offset_retention_days": {"type": "integer"},
            },
            "required": [],
        },
    },
    {
        "name": "compute_stream_capacity",
        "description": "Estimate replicated topic storage (TB) and throughput (MB/s).",
        "input_schema": {
            "type": "object",
            "properties": {
                "events_per_sec": {"type": "number"},
                "avg_event_bytes": {"type": "number"},
                "replication_factor": {"type": "integer"},
                "retention_days": {"type": "number"},
                "compression_ratio": {"type": "number"},
            },
            "required": ["events_per_sec", "avg_event_bytes", "replication_factor", "retention_days"],
        },
    },
    {
        "name": "render_streaming_review",
        "description": "Render a Markdown event-streaming platform review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic_name": {"type": "string"},
                "partitions_cfg": {"type": "object"},
                "retention_cfg": {"type": "object"},
                "registry_cfg": {"type": "object"},
                "capacity_cfg": {"type": "object"},
            },
            "required": ["topic_name"],
        },
    },
]


def _audit_partition_and_groups(args: dict[str, Any]) -> dict[str, Any]:
    parts = int(args.get("partitions", 0))
    max_cons = int(args.get("max_consumers", parts))
    rf = int(args.get("replication_factor", 0))
    min_isr = int(args.get("min_insync_replicas", 1))
    unclean = bool(args.get("unclean_leader_election", False))
    assignor = str(args.get("assignor", "range")).strip().lower()
    key_card = int(args.get("partition_key_cardinality", max(parts * 100, 100)))

    if parts <= 0 or rf <= 0 or min_isr <= 0:
        raise ValueError("partitions, replication_factor, and min_insync_replicas must be positive")

    blockers: list[str] = []
    warnings: list[str] = []

    if rf < 3:
        blockers.append(f"Replication factor ({rf}) < 3 risks data loss during broker maintenance/failure.")
    if min_isr < 2:
        blockers.append(f"min_insync_replicas ({min_isr}) < 2 allows single-node acks without redundancy.")
    if unclean:
        blockers.append("Disable unclean_leader_election to prevent silent committed-message loss.")
    if max_cons > parts:
        warnings.append(f"max_consumers ({max_cons}) exceeds partitions ({parts}); extra consumers sit idle.")
    if key_card < parts * 10:
        warnings.append(f"Low partition_key_cardinality ({key_card}) for {parts} partitions risks hot-partition skew.")
    if "cooperative" not in assignor:
        warnings.append(f"Assignor '{assignor}' causes stop-the-world rebalances; prefer cooperative_sticky.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "partitions": parts,
        "replication_factor": rf,
        "min_insync_replicas": min_isr,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_retention_compaction(args: dict[str, Any]) -> dict[str, Any]:
    policy = str(args.get("cleanup_policy", "")).strip().lower()
    if policy not in _CLEANUP_POLICIES:
        raise ValueError(f"cleanup_policy must be one of {sorted(_CLEANUP_POLICIES)}")
    ret_days = int(args.get("retention_days", 7))
    tomb_hrs = float(args.get("tombstone_retention_hours", 24.0))
    max_kb = float(args.get("max_message_kb", 1024.0))
    codec = str(args.get("compression_codec", "lz4")).strip().lower()

    blockers: list[str] = []
    warnings: list[str] = []

    if "delete" in policy and ret_days <= 0:
        blockers.append("Delete retention policy requires positive retention_days.")
    if "compact" in policy and tomb_hrs < 24.0:
        warnings.append(f"Compacted topic tombstone_retention_hours ({tomb_hrs}h) < 24h may resurrect deleted keys.")
    if max_kb > 2048.0:
        warnings.append(f"max_message_kb ({max_kb}KB) > 2MB; use claim-check storage for large blobs.")
    if codec in {"none", "uncompressed", ""}:
        warnings.append("Enable compression (lz4, zstd, or snappy) to reduce broker disk and network load.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "cleanup_policy": policy, "retention_days": ret_days, "blockers": blockers, "warnings": warnings}


def _audit_registry_and_lag(args: dict[str, Any]) -> dict[str, Any]:
    reg_on = bool(args.get("schema_registry_enabled", False))
    compat = str(args.get("compatibility_mode", "none")).strip().lower()
    lag_alert = bool(args.get("lag_alert_configured", False))
    offset_days = int(args.get("offset_retention_days", 7))

    blockers: list[str] = []
    warnings: list[str] = []

    if not reg_on:
        blockers.append("Enable Schema Registry to prevent breaking producer/consumer payloads.")
    elif compat not in _SAFE_COMPAT:
        blockers.append(f"Schema compatibility_mode '{compat}' is unsafe; use backward or full.")
    if not lag_alert:
        blockers.append("Configure consumer-lag alerts routed to the owning service team.")
    if offset_days < 7:
        warnings.append(f"offset_retention_days ({offset_days}d) < 7d risks losing offsets for paused consumers.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "compatibility_mode": compat, "offset_retention_days": offset_days, "blockers": blockers, "warnings": warnings}


def _compute_stream_capacity(args: dict[str, Any]) -> dict[str, Any]:
    eps = float(args.get("events_per_sec", 0))
    avg_b = float(args.get("avg_event_bytes", 0))
    rf = int(args.get("replication_factor", 0))
    ret_days = float(args.get("retention_days", 0))
    comp_ratio = float(args.get("compression_ratio", 0.5))
    if eps <= 0 or avg_b <= 0 or rf <= 0 or ret_days <= 0 or not (0.05 <= comp_ratio <= 1.0):
        raise ValueError("invalid stream capacity parameters")

    raw_mb_s = (eps * avg_b) / (1024.0 * 1024.0)
    comp_mb_s = raw_mb_s * comp_ratio
    repl_mb_s = comp_mb_s * rf
    total_sec = ret_days * 86400.0
    storage_tb = (repl_mb_s * total_sec) / (1024.0 * 1024.0)
    return {
        "raw_ingest_mb_s": round(raw_mb_s, 3),
        "compressed_ingest_mb_s": round(comp_mb_s, 3),
        "replicated_write_mb_s": round(repl_mb_s, 3),
        "total_storage_tb": round(storage_tb, 3),
        "retention_days": ret_days,
        "replication_factor": rf,
    }


def _render_streaming_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("topic_name", "")).strip()
    if not name:
        raise ValueError("topic_name is required")

    sections: list[str] = [f"# Event-Streaming Platform Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("partitions_cfg"), dict):
        r = _audit_partition_and_groups(args["partitions_cfg"])
        statuses.append(r["status"])
        sections.extend(["## 1. Partitions & Durability", f"- Status: **{r['status']}** (`{r['partitions']}` parts, RF=`{r['replication_factor']}`, minISR=`{r['min_insync_replicas']}`)", ""])
    if isinstance(args.get("retention_cfg"), dict):
        r = _audit_retention_compaction(args["retention_cfg"])
        statuses.append(r["status"])
        sections.extend(["## 2. Retention & Compaction", f"- Status: **{r['status']}** (policy `{r['cleanup_policy']}`, `{r['retention_days']}d`)", ""])
    if isinstance(args.get("registry_cfg"), dict):
        r = _audit_registry_and_lag(args["registry_cfg"])
        statuses.append(r["status"])
        sections.extend(["## 3. Schema Registry & Lag", f"- Status: **{r['status']}** (compat `{r['compatibility_mode']}`)", ""])
    if isinstance(args.get("capacity_cfg"), dict):
        c = _compute_stream_capacity(args["capacity_cfg"])
        sections.extend(["## 4. Capacity Estimate", f"- Ingest: `{c['compressed_ingest_mb_s']} MB/s` | Total Storage: `{c['total_storage_tb']} TB`", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "topic_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_partition_and_groups": _audit_partition_and_groups,
    "audit_retention_compaction": _audit_retention_compaction,
    "audit_registry_and_lag": _audit_registry_and_lag,
    "compute_stream_capacity": _compute_stream_capacity,
    "render_streaming_review": _render_streaming_review,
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
    parser = argparse.ArgumentParser(prog="streaming-arch-kit")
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
