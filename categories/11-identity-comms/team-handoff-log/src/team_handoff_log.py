"""Pure-stdlib shift-handoff checklist and acknowledgment SLA tracker."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-team-handoff-log"

REQUIRED_CHECKLIST: tuple[str, ...] = (
    "active_incidents_reviewed",
    "open_followups_assigned",
    "monitoring_verified",
    "runbook_links_attached",
)

DEFAULT_SLA_MINUTES: dict[str, int] = {
    "sev1": 5,
    "sev2": 15,
    "sev3": 30,
    "routine": 60,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_handoff_log",
        "description": "Validate shift-handoff records for required owners, timestamps, and checklist completion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "required_checklist": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "track_ack_sla",
        "description": "Track acknowledgment lag, unacked handoffs, p95 response time, and SLA breaches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "sla_minutes": {"type": "object"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "detect_recurring_issues",
        "description": "Detect repeated alert signatures or incident tags occurring across handoffs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "min_occurrences": {"type": "integer", "minimum": 2},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "score_handoff_readiness",
        "description": "Score each handoff 0-100 across checklist completeness, ack SLA, and open blockers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "required_checklist": {"type": "array", "items": {"type": "string"}},
                "sla_minutes": {"type": "object"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "render_handoff_markdown",
        "description": "Export a formatted Markdown handoff summary and SLA scorecard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "required_checklist": {"type": "array", "items": {"type": "string"}},
                "sla_minutes": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["entries"],
        },
    },
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def _merge_sla(sla_minutes: dict[str, Any] | None) -> dict[str, int]:
    merged = dict(DEFAULT_SLA_MINUTES)
    if sla_minutes:
        if not isinstance(sla_minutes, dict):
            raise ValueError("sla_minutes must be an object")
        for k, v in sla_minutes.items():
            iv = int(v)
            if iv <= 0:
                raise ValueError(f"SLA target for '{k}' must be positive")
            merged[str(k).strip().lower()] = iv
    return merged


def _validate_entry_list(entries: list[dict[str, Any]]) -> None:
    if not isinstance(entries, list) or not entries:
        raise ValueError("entries must be a non-empty list")
    for idx, e in enumerate(entries):
        if not isinstance(e, dict):
            raise ValueError(f"entries[{idx}] must be an object")


def validate_handoff_log(
    entries: list[dict[str, Any]],
    required_checklist: list[str] | None = None,
) -> dict[str, Any]:
    """Validate shift-handoff entries for required owners, summaries, and checklist items."""
    _validate_entry_list(entries)
    req_items = [str(x).strip() for x in (required_checklist or list(REQUIRED_CHECKLIST)) if str(x).strip()]

    results: list[dict[str, Any]] = []
    valid_count = 0
    for idx, entry in enumerate(entries):
        eid = str(entry.get("id", f"handoff-{idx + 1}")).strip()
        missing_fields: list[str] = []
        for field in ("outgoing", "incoming", "summary"):
            if not str(entry.get(field, "")).strip():
                missing_fields.append(field)
        if entry.get("handoff_min") is None:
            missing_fields.append("handoff_min")
        if str(entry.get("outgoing", "")).strip() and str(entry.get("outgoing", "")).strip() == str(entry.get("incoming", "")).strip():
            missing_fields.append("distinct_incoming_owner")

        checklist = entry.get("checklist", {})
        if not isinstance(checklist, dict):
            checklist = {}
        missing_checks = [k for k in req_items if not bool(checklist.get(k, False))]
        is_valid = not missing_fields and not missing_checks
        if is_valid:
            valid_count += 1
        results.append({
            "id": eid,
            "valid": is_valid,
            "missing_fields": missing_fields,
            "missing_checklist": missing_checks,
        })

    return {
        "entry_count": len(entries),
        "valid_count": valid_count,
        "invalid_count": len(entries) - valid_count,
        "required_checklist": req_items,
        "entries": results,
    }


def track_ack_sla(
    entries: list[dict[str, Any]],
    sla_minutes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Track acknowledgment lag, unacked handoffs, p95 response time, and SLA breaches."""
    _validate_entry_list(entries)
    sla_map = _merge_sla(sla_minutes)

    lags: list[float] = []
    unacked: list[str] = []
    breaches: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []

    for idx, entry in enumerate(entries):
        eid = str(entry.get("id", f"handoff-{idx + 1}")).strip()
        sev = str(entry.get("severity", "routine")).strip().lower()
        target = sla_map.get(sev, sla_map["routine"])
        handoff_min = float(entry.get("handoff_min", 0))
        ack_min = entry.get("ack_min")

        if ack_min is None:
            unacked.append(eid)
            breaches.append({"id": eid, "severity": sev, "reason": "unacked", "target_min": target})
            rows.append({"id": eid, "severity": sev, "lag_min": None, "target_min": target, "status": "unacked"})
            continue

        lag = round(float(ack_min) - handoff_min, 2)
        if lag < 0:
            raise ValueError(f"Entry '{eid}' ack_min cannot precede handoff_min")
        lags.append(lag)
        if lag > target:
            status = "breach"
            breaches.append({"id": eid, "severity": sev, "reason": "sla_exceeded", "lag_min": lag, "target_min": target})
        else:
            status = "met"
        rows.append({"id": eid, "severity": sev, "lag_min": lag, "target_min": target, "status": status})

    mean_lag = round(sum(lags) / len(lags), 2) if lags else 0.0
    return {
        "entry_count": len(entries),
        "acked_count": len(lags),
        "unacked_count": len(unacked),
        "unacked_ids": unacked,
        "breach_count": len(breaches),
        "mean_lag_min": mean_lag,
        "p95_lag_min": _percentile(lags, 95.0),
        "breaches": breaches,
        "rows": rows,
    }


def detect_recurring_issues(
    entries: list[dict[str, Any]],
    min_occurrences: int = 2,
) -> dict[str, Any]:
    """Identify alert signatures or issue tags repeating across multiple handoffs."""
    _validate_entry_list(entries)
    threshold = int(min_occurrences)
    if threshold < 2:
        raise ValueError("min_occurrences must be >= 2")

    counts: dict[str, list[str]] = {}
    for idx, entry in enumerate(entries):
        eid = str(entry.get("id", f"handoff-{idx + 1}")).strip()
        seen_in_entry: set[str] = set()
        for raw in entry.get("issues", []):
            key = str(raw).strip().lower()
            if key and key not in seen_in_entry:
                seen_in_entry.add(key)
                counts.setdefault(key, []).append(eid)

    recurring = [
        {"issue": issue, "occurrences": len(eids), "handoff_ids": eids}
        for issue, eids in counts.items()
        if len(eids) >= threshold
    ]
    recurring.sort(key=lambda r: (-r["occurrences"], r["issue"]))
    return {
        "min_occurrences": threshold,
        "recurring_count": len(recurring),
        "recurring": recurring,
    }


def score_handoff_readiness(
    entries: list[dict[str, Any]],
    required_checklist: list[str] | None = None,
    sla_minutes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score each handoff 0-100 across completeness, ack SLA, and open blocker counts."""
    val_rep = validate_handoff_log(entries, required_checklist=required_checklist)
    sla_rep = track_ack_sla(entries, sla_minutes=sla_minutes)
    req_len = max(1, len(val_rep["required_checklist"]))

    scores: list[dict[str, Any]] = []
    for entry, vrow, srow in zip(entries, val_rep["entries"], sla_rep["rows"]):
        check_done = req_len - len(vrow["missing_checklist"])
        check_pts = (check_done / req_len) * 40.0
        field_pts = 20.0 if not vrow["missing_fields"] else max(0.0, 20.0 - 5.0 * len(vrow["missing_fields"]))
        sla_pts = 25.0 if srow["status"] == "met" else (10.0 if srow["status"] == "breach" else 0.0)
        blockers = int(entry.get("open_blockers", 0))
        blocker_pts = max(0.0, 15.0 - blockers * 5.0)
        total = round(check_pts + field_pts + sla_pts + blocker_pts, 1)
        band = "green" if total >= 85.0 else ("amber" if total >= 60.0 else "red")
        scores.append({
            "id": vrow["id"],
            "score": total,
            "band": band,
            "sla_status": srow["status"],
            "open_blockers": blockers,
        })

    avg = round(sum(s["score"] for s in scores) / len(scores), 1)
    return {
        "entry_count": len(scores),
        "average_score": avg,
        "red_count": sum(1 for s in scores if s["band"] == "red"),
        "scores": scores,
    }


def render_handoff_markdown(
    entries: list[dict[str, Any]],
    required_checklist: list[str] | None = None,
    sla_minutes: dict[str, Any] | None = None,
    title: str = "Shift Handoff Report",
) -> dict[str, Any]:
    """Render a concise Markdown shift handoff report with SLA and readiness metrics."""
    sla_rep = track_ack_sla(entries, sla_minutes=sla_minutes)
    rec_rep = detect_recurring_issues(entries)
    sc_rep = score_handoff_readiness(entries, required_checklist=required_checklist, sla_minutes=sla_minutes)

    lines = [
        f"# {title}",
        "",
        f"- Entries: {sc_rep['entry_count']} | Avg Score: {sc_rep['average_score']} | Breaches: {sla_rep['breach_count']} | Recurring: {rec_rep['recurring_count']}",
        "",
        "| Handoff | Severity | Ack Lag (m) | SLA | Score | Band |",
        "| --- | --- | ---: | --- | ---: | --- |",
    ]
    for srow, sc in zip(sla_rep["rows"], sc_rep["scores"]):
        lag_txt = str(srow["lag_min"]) if srow["lag_min"] is not None else "unacked"
        lines.append(
            f"| {sc['id']} | {srow['severity']} | {lag_txt} | {srow['status']} | {sc['score']} | {sc['band']} |"
        )
    return {"format": "markdown", "content": "\n".join(lines), "entry_count": sc_rep["entry_count"]}


_HANDLERS = {
    "validate_handoff_log": validate_handoff_log,
    "track_ack_sla": track_ack_sla,
    "detect_recurring_issues": detect_recurring_issues,
    "score_handoff_readiness": score_handoff_readiness,
    "render_handoff_markdown": render_handoff_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Shift-handoff checklist and ack SLA tracker")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
