"""Pure-stdlib CDC snapshot and binlog upsert/delete merge simulator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-etl-cdc-merger"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "merge_cdc_stream",
        "description": "Merge a base snapshot with CDC insert/update/delete events ordered by LSN.",
        "input_schema": {
            "type": "object",
            "required": ["snapshot", "events"],
            "properties": {
                "snapshot": {"type": "array"},
                "events": {"type": "array"},
                "key_field": {"type": "string"},
                "snapshot_lsn": {"type": "integer"},
                "include_tombstones": {"type": "boolean"},
            },
        },
    },
    {
        "name": "compact_change_log",
        "description": "Compact a CDC event log per primary key while honoring tombstone retention.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
                "tombstone_min_lsn": {"type": "integer"},
            },
        },
    },
    {
        "name": "detect_schema_drift",
        "description": "Detect added columns, dropped fields, and type changes between snapshot and CDC.",
        "input_schema": {
            "type": "object",
            "required": ["snapshot", "events"],
            "properties": {
                "snapshot": {"type": "array"},
                "events": {"type": "array"},
            },
        },
    },
    {
        "name": "verify_lsn_continuity",
        "description": "Check CDC event LSN sequence for duplicates, gaps, and regressions.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
                "start_lsn": {"type": "integer"},
            },
        },
    },
    {
        "name": "audit_cdc_pipeline",
        "description": "Audit a CDC pipeline configuration for replay, tombstone, and drift hazards.",
        "input_schema": {
            "type": "object",
            "required": ["config"],
            "properties": {
                "config": {"type": "object"},
            },
        },
    },
]

_VALID_OPS = {"insert", "update", "delete", "upsert"}


def _type_tag(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "bool"
    if isinstance(val, int):
        return "int"
    if isinstance(val, float):
        return "float"
    if isinstance(val, str):
        return "str"
    if isinstance(val, list):
        return "list"
    if isinstance(val, dict):
        return "dict"
    return type(val).__name__


def merge_cdc_stream(args: dict[str, Any]) -> dict[str, Any]:
    """Apply CDC events on top of snapshot rows respecting LSN watermarks."""
    snapshot = args.get("snapshot")
    events = args.get("events")
    if not isinstance(snapshot, list) or not isinstance(events, list):
        raise ValueError("snapshot and events must be lists")
    key_field = str(args.get("key_field", "id"))
    snapshot_lsn = int(args.get("snapshot_lsn", 0))
    include_tombstones = bool(args.get("include_tombstones", False))

    table: dict[Any, dict[str, Any]] = {}
    key_lsn: dict[Any, int] = {}
    tombstones: set[Any] = set()

    for idx, row in enumerate(snapshot):
        if not isinstance(row, dict) or key_field not in row:
            raise ValueError(f"snapshot[{idx}] must be an object containing '{key_field}'")
        pk = row[key_field]
        table[pk] = dict(row)
        key_lsn[pk] = snapshot_lsn

    applied = 0
    skipped_stale = 0
    out_of_order = 0
    deleted_count = 0
    prev_arrival_lsn: int | None = None
    warnings: list[str] = []

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object")
        op = str(ev.get("op", "")).lower()
        if op not in _VALID_OPS:
            raise ValueError(f"events[{idx}].op must be one of {sorted(_VALID_OPS)}")
        lsn = int(ev.get("lsn", 0))
        if prev_arrival_lsn is not None and lsn < prev_arrival_lsn:
            out_of_order += 1
        prev_arrival_lsn = lsn if prev_arrival_lsn is None else max(prev_arrival_lsn, lsn)

        after = ev.get("after")
        pk = ev.get("key")
        if pk is None and isinstance(after, dict):
            pk = after.get(key_field)
        if pk is None:
            raise ValueError(f"events[{idx}] missing key / after.{key_field}")

        if lsn <= key_lsn.get(pk, -1):
            skipped_stale += 1
            continue

        if op == "delete":
            table.pop(pk, None)
            tombstones.add(pk)
            key_lsn[pk] = lsn
            deleted_count += 1
            applied += 1
        else:
            if not isinstance(after, dict):
                raise ValueError(f"events[{idx}] with op='{op}' requires object 'after'")
            if op == "update" and pk in tombstones:
                warnings.append(f"update_after_delete:key={pk}:lsn={lsn}")
            row_copy = dict(after)
            row_copy.setdefault(key_field, pk)
            table[pk] = row_copy
            tombstones.discard(pk)
            key_lsn[pk] = lsn
            applied += 1

    rows = [table[k] for k in sorted(table.keys(), key=lambda x: str(x))]
    result: dict[str, Any] = {
        "key_field": key_field,
        "snapshot_count": len(snapshot),
        "event_count": len(events),
        "applied_count": applied,
        "skipped_stale_count": skipped_stale,
        "out_of_order_count": out_of_order,
        "deleted_count": deleted_count,
        "high_watermark_lsn": max(key_lsn.values(), default=snapshot_lsn),
        "row_count": len(rows),
        "warnings": warnings,
        "rows": rows,
    }
    if include_tombstones:
        result["tombstones"] = sorted(tombstones, key=lambda x: str(x))
    return result


def compact_change_log(args: dict[str, Any]) -> dict[str, Any]:
    """Keep only the highest-LSN event per key, dropping old tombstones."""
    events = args.get("events")
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    min_tomb_lsn = args.get("tombstone_min_lsn")
    latest: dict[Any, dict[str, Any]] = {}
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict) or "key" not in ev:
            raise ValueError(f"events[{idx}] must be an object with 'key'")
        key = ev["key"]
        lsn = int(ev.get("lsn", 0))
        if key not in latest or lsn >= int(latest[key].get("lsn", 0)):
            latest[key] = dict(ev)

    compacted: list[dict[str, Any]] = []
    purged_tombstones = 0
    for key in sorted(latest.keys(), key=lambda x: str(x)):
        ev = latest[key]
        is_del = str(ev.get("op", "")).lower() == "delete"
        if is_del and min_tomb_lsn is not None and int(ev.get("lsn", 0)) < int(min_tomb_lsn):
            purged_tombstones += 1
            continue
        compacted.append(ev)

    ratio = round(1.0 - (len(compacted) / len(events)), 4) if events else 0.0
    return {
        "input_events": len(events),
        "compacted_events": len(compacted),
        "purged_tombstones": purged_tombstones,
        "reduction_ratio": ratio,
        "events": sorted(compacted, key=lambda e: int(e.get("lsn", 0))),
    }


def detect_schema_drift(args: dict[str, Any]) -> dict[str, Any]:
    """Compare column sets and inferred types between snapshot and CDC payloads."""
    snapshot = args.get("snapshot")
    events = args.get("events")
    if not isinstance(snapshot, list) or not isinstance(events, list):
        raise ValueError("snapshot and events must be lists")

    base_types: dict[str, set[str]] = {}
    for row in snapshot:
        if isinstance(row, dict):
            for k, v in row.items():
                tag = _type_tag(v)
                if tag != "null":
                    base_types.setdefault(str(k), set()).add(tag)

    cdc_types: dict[str, set[str]] = {}
    for ev in events:
        if isinstance(ev, dict) and isinstance(ev.get("after"), dict):
            for k, v in ev["after"].items():
                tag = _type_tag(v)
                if tag != "null":
                    cdc_types.setdefault(str(k), set()).add(tag)

    base_cols = set(base_types.keys())
    cdc_cols = set(cdc_types.keys())
    added = sorted(cdc_cols - base_cols)
    dropped = sorted(base_cols - cdc_cols)
    type_shifts: list[dict[str, Any]] = []
    for col in sorted(base_cols & cdc_cols):
        if not cdc_types[col].issubset(base_types[col]):
            type_shifts.append(
                {
                    "column": col,
                    "snapshot_types": sorted(base_types[col]),
                    "cdc_types": sorted(cdc_types[col]),
                }
            )

    return {
        "drift_detected": bool(added or dropped or type_shifts),
        "added_columns": added,
        "dropped_columns": dropped,
        "type_shifts": type_shifts,
    }


def verify_lsn_continuity(args: dict[str, Any]) -> dict[str, Any]:
    """Audit event LSNs for duplicates, gaps, and out-of-order regressions."""
    events = args.get("events")
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")
    start_lsn = args.get("start_lsn")

    seen: set[int] = set()
    duplicates: list[int] = []
    regressions: list[dict[str, int]] = []
    gaps: list[dict[str, int]] = []
    prev: int | None = int(start_lsn) - 1 if start_lsn is not None else None

    for idx, ev in enumerate(events):
        lsn = int(ev.get("lsn", 0)) if isinstance(ev, dict) else int(ev)
        if lsn in seen:
            duplicates.append(lsn)
        seen.add(lsn)
        if prev is not None:
            if lsn < prev:
                regressions.append({"index": idx, "prev_lsn": prev, "lsn": lsn})
            elif lsn > prev + 1:
                gaps.append({"from_lsn": prev + 1, "to_lsn": lsn - 1})
        prev = lsn if prev is None else max(prev, lsn)

    return {
        "event_count": len(events),
        "clean": not (duplicates or regressions or gaps),
        "duplicate_lsns": duplicates,
        "regressions": regressions,
        "gaps": gaps,
        "max_lsn": max(seen),
    }


def audit_cdc_pipeline(args: dict[str, Any]) -> dict[str, Any]:
    """Audit a CDC pipeline configuration dictionary for operational defects."""
    cfg = args.get("config")
    if not isinstance(cfg, dict):
        raise ValueError("config must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    if not cfg.get("lsn_watermark_enabled", False):
        findings.append({"severity": "high", "issue": "no_lsn_watermark", "detail": "replays may overwrite newer records"})
        score -= 30
    if int(cfg.get("tombstone_retention_hours", 0)) < 24:
        findings.append({"severity": "medium", "issue": "short_tombstone_ttl", "detail": "tombstones purged under 24h risk zombie rows"})
        score -= 18
    if not cfg.get("schema_drift_guard", False):
        findings.append({"severity": "medium", "issue": "no_schema_drift_guard", "detail": "silent column changes can break downstream sinks"})
        score -= 15
    if not cfg.get("dead_letter_enabled", False):
        findings.append({"severity": "low", "issue": "no_dlq", "detail": "malformed CDC frames lack dead-letter isolation"})
        score -= 10

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "merge_cdc_stream": merge_cdc_stream,
    "compact_change_log": compact_change_log,
    "detect_schema_drift": detect_schema_drift,
    "verify_lsn_continuity": verify_lsn_continuity,
    "audit_cdc_pipeline": audit_cdc_pipeline,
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
