"""Offline event-driven architecture review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-event-driven-kit"

_REQUIRED_ENVELOPE = ("event_id", "event_type", "schema_version", "occurred_at", "source")
_SAFE_COMPAT = {"backward", "backward_transitive", "full", "full_transitive", "forward"}
_BACKPRESSURE_MODES = {"pause_resume", "bounded_queue", "token_bucket", "shed_load", "adaptive_concurrency"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_event_schemas",
        "description": "Audit event envelope completeness, compatibility modes, and payload sizes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "max_payload_kb": {"type": "number"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "audit_consumer_resilience",
        "description": "Audit consumers for idempotency, DLQ routing, owners, retries, and backoff.",
        "input_schema": {
            "type": "object",
            "properties": {
                "consumers": {"type": "array", "items": {"type": "object"}},
                "max_retry_ceiling": {"type": "integer"},
            },
            "required": ["consumers"],
        },
    },
    {
        "name": "evaluate_ordering_backpressure",
        "description": "Evaluate partition keys, ordering scope, backpressure mode, and lag readiness.",
        "input_schema": {
            "type": "object",
            "properties": {
                "streams": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["streams"],
        },
    },
    {
        "name": "check_outbox_and_replay",
        "description": "Verify transactional outbox publishing, retention days, and replay safety.",
        "input_schema": {
            "type": "object",
            "properties": {
                "topics": {"type": "array", "items": {"type": "object"}},
                "min_retention_days": {"type": "integer"},
            },
            "required": ["topics"],
        },
    },
    {
        "name": "render_eda_review",
        "description": "Render a Markdown event-driven architecture review report and gate status.",
        "input_schema": {
            "type": "object",
            "properties": {
                "system_name": {"type": "string"},
                "events": {"type": "array", "items": {"type": "object"}},
                "consumers": {"type": "array", "items": {"type": "object"}},
                "streams": {"type": "array", "items": {"type": "object"}},
                "topics": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["system_name"],
        },
    },
]


def _audit_event_schemas(args: dict[str, Any]) -> dict[str, Any]:
    events = args.get("events")
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")
    max_kb = float(args.get("max_payload_kb", 64.0))
    if max_kb <= 0:
        raise ValueError("max_payload_kb must be positive")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for ev in events:
        if not isinstance(ev, dict) or not ev.get("name"):
            raise ValueError("each event requires a name")
        name = str(ev["name"]).strip()
        env_fields = {str(f).strip().lower() for f in ev.get("envelope_fields", [])}
        missing_env = [f for f in _REQUIRED_ENVELOPE if f not in env_fields]
        compat = str(ev.get("compatibility", "none")).strip().lower()
        payload_kb = float(ev.get("max_payload_kb", 0.0))
        carries_blobs = bool(ev.get("embeds_binary_blobs", False))

        issues: list[str] = []
        if missing_env:
            issues.append("missing_envelope_fields")
            blockers.append(f"Event '{name}' missing envelope keys: {', '.join(missing_env)}.")
        if compat not in _SAFE_COMPAT:
            issues.append("unsafe_schema_compatibility")
            blockers.append(f"Event '{name}' uses unsafe/unset compatibility mode '{compat}'.")
        if payload_kb > max_kb:
            issues.append("oversized_payload")
            warnings.append(f"Event '{name}' max payload ({payload_kb}KB) exceeds {max_kb}KB; use claim-check pattern.")
        if carries_blobs:
            issues.append("embedded_binary_blob")
            warnings.append(f"Event '{name}' embeds binary blobs; store externally and pass reference IDs.")

        details.append({
            "name": name,
            "compatibility": compat,
            "missing_envelope_fields": missing_env,
            "max_payload_kb": payload_kb,
            "issues": issues,
        })

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_events": len(events),
        "clean_events": sum(1 for d in details if not d["issues"]),
        "blockers": blockers,
        "warnings": warnings,
        "events": details,
    }


def _audit_consumer_resilience(args: dict[str, Any]) -> dict[str, Any]:
    consumers = args.get("consumers")
    if not isinstance(consumers, list) or not consumers:
        raise ValueError("consumers must be a non-empty list")
    max_retry_ceil = int(args.get("max_retry_ceiling", 10))

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for c in consumers:
        if not isinstance(c, dict) or not c.get("name"):
            raise ValueError("each consumer requires a name")
        name = str(c["name"]).strip()
        idempotent = bool(c.get("idempotent", False))
        dlq_ok = bool(c.get("dlq_configured", False))
        dlq_owner = str(c.get("dlq_owner", "")).strip()
        dlq_alert = bool(c.get("dlq_alerted", True))
        max_retries = int(c.get("max_retries", -1))
        backoff = bool(c.get("exponential_backoff", False))

        issues: list[str] = []
        if not idempotent:
            issues.append("not_idempotent")
            blockers.append(f"Consumer '{name}' is not idempotent for at-least-once delivery.")
        if not dlq_ok:
            issues.append("missing_dlq")
            blockers.append(f"Consumer '{name}' has no dead-letter queue (DLQ) configured.")
        elif not dlq_owner:
            issues.append("missing_dlq_owner")
            warnings.append(f"Consumer '{name}' DLQ lacks an assigned owner team.")
        if dlq_ok and not dlq_alert:
            issues.append("dlq_unmonitored")
            warnings.append(f"Consumer '{name}' DLQ has no alert wired.")
        if max_retries < 0 or max_retries > max_retry_ceil:
            issues.append("unbounded_or_excessive_retries")
            blockers.append(f"Consumer '{name}' max_retries ({max_retries}) must be within [0, {max_retry_ceil}].")
        if not backoff and max_retries > 0:
            issues.append("no_exponential_backoff")
            warnings.append(f"Consumer '{name}' retries without exponential backoff/jitter.")

        details.append({
            "name": name,
            "idempotent": idempotent,
            "dlq_configured": dlq_ok,
            "max_retries": max_retries,
            "issues": issues,
        })

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_consumers": len(consumers),
        "blockers": blockers,
        "warnings": warnings,
        "consumers": details,
    }


def _evaluate_ordering_backpressure(args: dict[str, Any]) -> dict[str, Any]:
    streams = args.get("streams")
    if not isinstance(streams, list) or not streams:
        raise ValueError("streams must be a non-empty list")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for st in streams:
        if not isinstance(st, dict) or not st.get("name"):
            raise ValueError("each stream requires a name")
        name = str(st["name"]).strip()
        requires_order = bool(st.get("requires_ordering", False))
        part_key = str(st.get("partition_key", "")).strip()
        prefetch = int(st.get("prefetch_limit", 0))
        bp_mode = str(st.get("backpressure_mode", "")).strip().lower()
        lag_alert = int(st.get("lag_alert_threshold", 0))
        max_lag_ok = int(st.get("peak_events_per_sec", 0))

        issues: list[str] = []
        if requires_order and not part_key:
            issues.append("missing_partition_key_for_ordering")
            blockers.append(f"Stream '{name}' requires ordering but specifies no partition_key.")
        if prefetch <= 0:
            issues.append("unbounded_prefetch")
            warnings.append(f"Stream '{name}' lacks a bounded prefetch_limit.")
        if bp_mode not in _BACKPRESSURE_MODES:
            issues.append("missing_backpressure_strategy")
            warnings.append(f"Stream '{name}' should declare a backpressure_mode from {sorted(_BACKPRESSURE_MODES)}.")
        if lag_alert <= 0:
            issues.append("missing_lag_alert")
            warnings.append(f"Stream '{name}' lacks a consumer lag_alert_threshold.")
        elif max_lag_ok > 0 and lag_alert > max_lag_ok * 300:
            issues.append("lag_alert_too_loose")
            warnings.append(f"Stream '{name}' lag alert ({lag_alert}) exceeds 5 minutes of peak traffic.")

        details.append({"name": name, "partition_key": part_key or None, "backpressure_mode": bp_mode or "none", "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_streams": len(streams),
        "blockers": blockers,
        "warnings": warnings,
        "streams": details,
    }


def _check_outbox_and_replay(args: dict[str, Any]) -> dict[str, Any]:
    topics = args.get("topics")
    if not isinstance(topics, list) or not topics:
        raise ValueError("topics must be a non-empty list")
    min_ret = int(args.get("min_retention_days", 7))

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for tp in topics:
        if not isinstance(tp, dict) or not tp.get("name"):
            raise ValueError("each topic requires a name")
        name = str(tp["name"]).strip()
        uses_outbox = bool(tp.get("transactional_outbox", False))
        ret_days = int(tp.get("retention_days", 0))
        replay_safe = bool(tp.get("replay_safe", False))
        checkpointing = bool(tp.get("offset_checkpointing", True))

        issues: list[str] = []
        if not uses_outbox:
            issues.append("dual_write_risk")
            warnings.append(f"Topic '{name}' does not use transactional outbox or CDC (dual-write risk).")
        if ret_days < min_ret:
            issues.append("short_retention_window")
            blockers.append(f"Topic '{name}' retention ({ret_days}d) < minimum replay window ({min_ret}d).")
        if not replay_safe:
            issues.append("unsafe_replay")
            warnings.append(f"Topic '{name}' consumers are not marked replay_safe.")
        if not checkpointing:
            issues.append("missing_checkpointing")
            blockers.append(f"Topic '{name}' lacks reliable offset checkpointing.")

        details.append({"name": name, "retention_days": ret_days, "transactional_outbox": uses_outbox, "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_topics": len(topics),
        "blockers": blockers,
        "warnings": warnings,
        "topics": details,
    }


def _render_eda_review(args: dict[str, Any]) -> dict[str, Any]:
    system_name = str(args.get("system_name", "")).strip()
    if not system_name:
        raise ValueError("system_name is required")

    sections: list[str] = [f"# Event-Driven Architecture Review: {system_name}", ""]
    statuses: list[str] = []

    if args.get("events"):
        r = _audit_event_schemas({"events": args["events"]})
        statuses.append(r["status"])
        sections.extend(["## 1. Event Schemas", f"- Status: **{r['status']}** (`{r['clean_events']}/{r['total_events']}` clean)", ""])
    if args.get("consumers"):
        r = _audit_consumer_resilience({"consumers": args["consumers"]})
        statuses.append(r["status"])
        sections.extend(["## 2. Consumer Resilience & DLQ", f"- Status: **{r['status']}** (`{r['total_consumers']}` consumers)", ""])
    if args.get("streams"):
        r = _evaluate_ordering_backpressure({"streams": args["streams"]})
        statuses.append(r["status"])
        sections.extend(["## 3. Ordering & Backpressure", f"- Status: **{r['status']}** (`{r['total_streams']}` streams)", ""])
    if args.get("topics"):
        r = _check_outbox_and_replay({"topics": args["topics"]})
        statuses.append(r["status"])
        sections.extend(["## 4. Outbox & Replay Readiness", f"- Status: **{r['status']}** (`{r['total_topics']}` topics)", ""])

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
    "audit_event_schemas": _audit_event_schemas,
    "audit_consumer_resilience": _audit_consumer_resilience,
    "evaluate_ordering_backpressure": _evaluate_ordering_backpressure,
    "check_outbox_and_replay": _check_outbox_and_replay,
    "render_eda_review": _render_eda_review,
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
    parser = argparse.ArgumentParser(prog="event-driven-kit")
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
