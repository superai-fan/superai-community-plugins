"""Follow-the-Sun On-Call Handoff Builder (superai-shift-handoff-log).

Pure Python 3.12 standard-library module compiling open incidents, pending
alerts, active silences, and maintenance windows into structured shift handoff
packets, expiring-silence checks, continuity scores, and Markdown briefings.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-shift-handoff-log"
DEFAULT_RUNBOOK_URL = "https://api.example.com/runbooks"
DEFAULT_STATUS_URL = "https://status.example.test/incidents"
SEVERITY_ORDER: dict[str, int] = {"SEV1": 1, "SEV2": 2, "SEV3": 3, "SEV4": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_handoff_packet",
        "description": "Compile open incidents, pending alerts, silences, and maintenance windows into a structured handoff packet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "team": {"type": "string", "default": "Core SRE"},
                "outgoing": {"type": "string"},
                "incoming": {"type": "string"},
                "shift_start": {"type": "string"},
                "shift_end": {"type": "string"},
                "incidents": {"type": "array", "items": {"type": "object"}, "default": []},
                "alerts": {"type": "array", "items": {"type": "object"}, "default": []},
                "silences": {"type": "array", "items": {"type": "object"}, "default": []},
                "maintenance_windows": {"type": "array", "items": {"type": "object"}, "default": []},
                "notes": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["outgoing", "incoming", "shift_start", "shift_end"],
        },
    },
    {
        "name": "detect_expiring_silences",
        "description": "Detect silences or maintenance windows expiring before or during the incoming shift window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shift_start": {"type": "string"},
                "shift_end": {"type": "string"},
                "silences": {"type": "array", "items": {"type": "object"}, "default": []},
                "maintenance_windows": {"type": "array", "items": {"type": "object"}, "default": []},
                "buffer_minutes": {"type": "integer", "minimum": 0, "default": 60},
            },
            "required": ["shift_start", "shift_end"],
        },
    },
    {
        "name": "score_handoff_continuity",
        "description": "Evaluate handoff completeness, ownership coverage, unacked alert risk, and silence coverage into a continuity score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "team": {"type": "string", "default": "Core SRE"},
                "outgoing": {"type": "string"},
                "incoming": {"type": "string"},
                "shift_start": {"type": "string"},
                "shift_end": {"type": "string"},
                "incidents": {"type": "array", "items": {"type": "object"}, "default": []},
                "alerts": {"type": "array", "items": {"type": "object"}, "default": []},
                "silences": {"type": "array", "items": {"type": "object"}, "default": []},
                "maintenance_windows": {"type": "array", "items": {"type": "object"}, "default": []},
            },
            "required": ["outgoing", "incoming", "shift_start", "shift_end"],
        },
    },
    {
        "name": "render_handoff_markdown",
        "description": "Render a structured follow-the-sun shift handoff Markdown briefing with priority checklist and escalation links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "team": {"type": "string", "default": "Core SRE"},
                "outgoing": {"type": "string"},
                "incoming": {"type": "string"},
                "shift_start": {"type": "string"},
                "shift_end": {"type": "string"},
                "incidents": {"type": "array", "items": {"type": "object"}, "default": []},
                "alerts": {"type": "array", "items": {"type": "object"}, "default": []},
                "silences": {"type": "array", "items": {"type": "object"}, "default": []},
                "maintenance_windows": {"type": "array", "items": {"type": "object"}, "default": []},
                "notes": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["outgoing", "incoming", "shift_start", "shift_end"],
        },
    },
]


def _parse_iso_utc(raw: str, field_name: str = "timestamp") -> datetime:
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 string")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 {field_name}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_shift_bounds(shift_start: str, shift_end: str) -> tuple[datetime, datetime]:
    start_dt = _parse_iso_utc(shift_start, "shift_start")
    end_dt = _parse_iso_utc(shift_end, "shift_end")
    if end_dt <= start_dt:
        raise ValueError("shift_end must be after shift_start")
    return start_dt, end_dt


def _normalize_incidents(raw_list: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_list or []):
        if not isinstance(raw, dict):
            raise ValueError(f"incidents[{idx}] must be an object")
        inc_id = str(raw.get("id", f"INC-{idx + 1:03d}")).strip()
        title = str(raw.get("title", "")).strip()
        if not title:
            raise ValueError(f"incidents[{idx}].title must be non-empty")
        sev = str(raw.get("severity", "SEV3")).strip().upper()
        if sev not in SEVERITY_ORDER:
            sev = "SEV3"
        items.append(
            {
                "id": inc_id,
                "title": title,
                "severity": sev,
                "status": str(raw.get("status", "open")).strip().lower(),
                "owner": str(raw.get("owner", "")).strip(),
                "next_step": str(raw.get("next_step", "")).strip(),
                "last_updated": str(raw.get("last_updated", "")).strip(),
                "status_url": f"{DEFAULT_STATUS_URL}/{inc_id.lower()}",
            }
        )
    items.sort(key=lambda r: (SEVERITY_ORDER[r["severity"]], r["id"]))
    return items


def _normalize_alerts(raw_list: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_list or []):
        if not isinstance(raw, dict):
            raise ValueError(f"alerts[{idx}] must be an object")
        rule = str(raw.get("rule", "")).strip()
        if not rule:
            raise ValueError(f"alerts[{idx}].rule must be non-empty")
        items.append(
            {
                "id": str(raw.get("id", f"ALT-{idx + 1:03d}")).strip(),
                "rule": rule,
                "service": str(raw.get("service", "core")).strip() or "core",
                "severity": str(raw.get("severity", "warning")).strip().lower(),
                "acknowledged": bool(raw.get("acknowledged", False)),
                "note": str(raw.get("note", "")).strip(),
            }
        )
    return items


def detect_expiring_silences(
    shift_start: str,
    shift_end: str,
    silences: list[dict[str, Any]] | None = None,
    maintenance_windows: list[dict[str, Any]] | None = None,
    buffer_minutes: int = 60,
) -> dict[str, Any]:
    """Identify silences and maintenance windows expiring during the incoming shift."""
    start_dt, end_dt = _validate_shift_bounds(shift_start, shift_end)
    buf_min = int(buffer_minutes)
    if buf_min < 0:
        raise ValueError("buffer_minutes must be non-negative")

    expiring: list[dict[str, Any]] = []
    active_beyond: list[dict[str, Any]] = []
    expired_already = 0

    def _inspect(kind: str, entries: list[dict[str, Any]] | None) -> None:
        nonlocal expired_already
        for idx, raw in enumerate(entries or []):
            if not isinstance(raw, dict):
                raise ValueError(f"{kind}[{idx}] must be an object")
            item_id = str(raw.get("id", f"{kind[:3].upper()}-{idx + 1:02d}")).strip()
            end_raw = raw.get("ends_at", raw.get("end_at", ""))
            exp_dt = _parse_iso_utc(str(end_raw), f"{kind}[{idx}].ends_at")
            owner = str(raw.get("owner", "")).strip()
            reason = str(raw.get("reason", raw.get("scope", "unspecified"))).strip()
            minutes_until_expiry = round((exp_dt - start_dt).total_seconds() / 60.0, 1)
            entry = {
                "kind": kind,
                "id": item_id,
                "reason": reason,
                "owner": owner,
                "ends_at": _fmt_utc(exp_dt),
                "minutes_from_shift_start": minutes_until_expiry,
            }
            if exp_dt < start_dt:
                expired_already += 1
            elif (exp_dt - end_dt).total_seconds() <= buf_min * 60.0:
                entry["urgency"] = "high" if minutes_until_expiry <= 120 else "medium"
                expiring.append(entry)
            else:
                active_beyond.append(entry)

    _inspect("silence", silences)
    _inspect("maintenance", maintenance_windows)
    expiring.sort(key=lambda r: r["minutes_from_shift_start"])

    return {
        "shift_start": _fmt_utc(start_dt),
        "shift_end": _fmt_utc(end_dt),
        "expiring_count": len(expiring),
        "active_beyond_shift_count": len(active_beyond),
        "already_expired_count": expired_already,
        "expiring_items": expiring,
        "active_beyond_shift": active_beyond,
    }


def build_handoff_packet(
    outgoing: str,
    incoming: str,
    shift_start: str,
    shift_end: str,
    team: str = "Core SRE",
    incidents: list[dict[str, Any]] | None = None,
    alerts: list[dict[str, Any]] | None = None,
    silences: list[dict[str, Any]] | None = None,
    maintenance_windows: list[dict[str, Any]] | None = None,
    notes: list[str] | None = None,
) -> dict[str, Any]:
    """Build a structured follow-the-sun shift handoff packet."""
    out_user = str(outgoing).strip()
    in_user = str(incoming).strip()
    if not out_user or not in_user:
        raise ValueError("outgoing and incoming engineer identifiers must be non-empty")
    start_dt, end_dt = _validate_shift_bounds(shift_start, shift_end)

    norm_inc = _normalize_incidents(incidents)
    norm_alerts = _normalize_alerts(alerts)
    expiry = detect_expiring_silences(
        shift_start=_fmt_utc(start_dt),
        shift_end=_fmt_utc(end_dt),
        silences=silences,
        maintenance_windows=maintenance_windows,
    )
    clean_notes = [str(n).strip() for n in (notes or []) if str(n).strip()]

    checklist: list[dict[str, Any]] = []
    for inc in norm_inc:
        if inc["status"] not in {"resolved", "closed"}:
            checklist.append(
                {
                    "priority": "P0" if inc["severity"] == "SEV1" else "P1",
                    "item": f"Review active {inc['severity']} incident {inc['id']}: {inc['title']}",
                    "checked": False,
                }
            )
    unacked = [a for a in norm_alerts if not a["acknowledged"]]
    if unacked:
        checklist.append(
            {
                "priority": "P1",
                "item": f"Acknowledge {len(unacked)} pending unacknowledged alert(s)",
                "checked": False,
            }
        )
    for exp in expiry["expiring_items"]:
        checklist.append(
            {
                "priority": "P2",
                "item": f"Monitor expiring {exp['kind']} {exp['id']} ending at {exp['ends_at']}",
                "checked": False,
            }
        )
    checklist.append(
        {
            "priority": "P2",
            "item": f"Confirm pager rotation transferred from {out_user} to {in_user}",
            "checked": False,
        }
    )

    digest = hashlib.sha256(f"{team}|{out_user}|{in_user}|{_fmt_utc(start_dt)}".encode("utf-8")).hexdigest()[:8].upper()
    open_incidents = [i for i in norm_inc if i["status"] not in {"resolved", "closed"}]
    return {
        "handoff_id": f"HO-{digest}",
        "team": str(team).strip() or "Core SRE",
        "outgoing": out_user,
        "incoming": in_user,
        "shift_start": _fmt_utc(start_dt),
        "shift_end": _fmt_utc(end_dt),
        "duration_hours": round((end_dt - start_dt).total_seconds() / 3600.0, 2),
        "open_incident_count": len(open_incidents),
        "unacked_alert_count": len(unacked),
        "expiring_silence_count": expiry["expiring_count"],
        "incidents": norm_inc,
        "alerts": norm_alerts,
        "expiring_silences": expiry["expiring_items"],
        "notes": clean_notes,
        "checklist": checklist,
        "runbook_hub": DEFAULT_RUNBOOK_URL,
    }


def score_handoff_continuity(
    outgoing: str,
    incoming: str,
    shift_start: str,
    shift_end: str,
    team: str = "Core SRE",
    incidents: list[dict[str, Any]] | None = None,
    alerts: list[dict[str, Any]] | None = None,
    silences: list[dict[str, Any]] | None = None,
    maintenance_windows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Score handoff completeness and readiness into ready, caution, or blocked."""
    packet = build_handoff_packet(
        outgoing=outgoing,
        incoming=incoming,
        shift_start=shift_start,
        shift_end=shift_end,
        team=team,
        incidents=incidents,
        alerts=alerts,
        silences=silences,
        maintenance_windows=maintenance_windows,
    )

    score = 100
    gaps: list[str] = []

    open_inc = [i for i in packet["incidents"] if i["status"] not in {"resolved", "closed"}]
    for inc in open_inc:
        if not inc["next_step"]:
            score -= 15
            gaps.append(f"incident {inc['id']} missing concrete next_step")
        if not inc["owner"]:
            score -= 10
            gaps.append(f"incident {inc['id']} missing owner")
        if inc["severity"] == "SEV1" and not inc["last_updated"]:
            score -= 15
            gaps.append(f"SEV1 incident {inc['id']} missing last_updated timestamp")

    if packet["unacked_alert_count"] > 0:
        penalty = min(30, packet["unacked_alert_count"] * 10)
        score -= penalty
        gaps.append(f"{packet['unacked_alert_count']} unacknowledged alert(s) remain")

    unowned_exp = [e for e in packet["expiring_silences"] if not e["owner"]]
    if unowned_exp:
        score -= min(15, len(unowned_exp) * 5)
        gaps.append(f"{len(unowned_exp)} expiring silence/maintenance item(s) lack owner")

    if outgoing.strip().lower() == incoming.strip().lower():
        score -= 20
        gaps.append("outgoing and incoming engineer are identical")

    final_score = max(0, score)
    if final_score >= 80:
        readiness = "ready"
    elif final_score >= 55:
        readiness = "caution"
    else:
        readiness = "blocked"

    return {
        "handoff_id": packet["handoff_id"],
        "continuity_score": final_score,
        "readiness": readiness,
        "gap_count": len(gaps),
        "gaps": gaps,
    }


def render_handoff_markdown(
    outgoing: str,
    incoming: str,
    shift_start: str,
    shift_end: str,
    team: str = "Core SRE",
    incidents: list[dict[str, Any]] | None = None,
    alerts: list[dict[str, Any]] | None = None,
    silences: list[dict[str, Any]] | None = None,
    maintenance_windows: list[dict[str, Any]] | None = None,
    notes: list[str] | None = None,
) -> dict[str, Any]:
    """Render a structured Markdown shift handoff briefing document."""
    packet = build_handoff_packet(
        outgoing=outgoing,
        incoming=incoming,
        shift_start=shift_start,
        shift_end=shift_end,
        team=team,
        incidents=incidents,
        alerts=alerts,
        silences=silences,
        maintenance_windows=maintenance_windows,
        notes=notes,
    )
    continuity = score_handoff_continuity(
        outgoing=outgoing,
        incoming=incoming,
        shift_start=shift_start,
        shift_end=shift_end,
        incidents=incidents,
        alerts=alerts,
        silences=silences,
        maintenance_windows=maintenance_windows,
    )

    lines: list[str] = [
        f"# Shift Handoff: {packet['handoff_id']} — {packet['team']}",
        "",
        f"- **Outgoing**: {packet['outgoing']} -> **Incoming**: {packet['incoming']}",
        f"- **Incoming Window (UTC)**: {packet['shift_start']} to {packet['shift_end']} ({packet['duration_hours']}h)",
        f"- **Continuity Score**: {continuity['continuity_score']}/100 ({continuity['readiness'].upper()})",
        f"- **Runbooks**: {packet['runbook_hub']}",
        "",
        "## Open Incidents",
    ]
    if packet["incidents"]:
        lines.append("| ID | Severity | Status | Owner | Title | Next Step |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for inc in packet["incidents"]:
            lines.append(
                f"| [{inc['id']}]({inc['status_url']}) | {inc['severity']} | {inc['status']} | "
                f"{inc['owner'] or 'unassigned'} | {inc['title'].replace('|', '/')} | "
                f"{(inc['next_step'] or 'TBD').replace('|', '/')} |"
            )
    else:
        lines.append("- No open incidents.")

    lines.extend(["", "## Pending Alerts"])
    if packet["alerts"]:
        for alt in packet["alerts"]:
            ack = "ACKED" if alt["acknowledged"] else "UNACKED"
            lines.append(f"- [{ack}] `{alt['rule']}` ({alt['service']}, {alt['severity']})")
    else:
        lines.append("- No pending alerts.")

    lines.extend(["", "## Expiring Silences & Maintenance"])
    if packet["expiring_silences"]:
        for exp in packet["expiring_silences"]:
            lines.append(
                f"- `{exp['id']}` ({exp['kind']}, {exp['urgency'].upper()}) ends {exp['ends_at']} "
                f"— {exp['reason']} (owner: {exp['owner'] or 'unassigned'})"
            )
    else:
        lines.append("- None expiring during this shift.")

    if packet["notes"]:
        lines.extend(["", "## Shift Notes"])
        lines.extend(f"- {note}" for note in packet["notes"])

    lines.extend(["", "## Incoming Shift Checklist"])
    for item in packet["checklist"]:
        lines.append(f"- [ ] **{item['priority']}** {item['item']}")

    if continuity["gaps"]:
        lines.extend(["", "## Continuity Gaps"])
        lines.extend(f"- {gap}" for gap in continuity["gaps"])

    return {
        "handoff_id": packet["handoff_id"],
        "continuity_score": continuity["continuity_score"],
        "readiness": continuity["readiness"],
        "markdown": "\n".join(lines),
    }


TOOL_HANDLERS = {
    "build_handoff_packet": build_handoff_packet,
    "detect_expiring_silences": detect_expiring_silences,
    "score_handoff_continuity": score_handoff_continuity,
    "render_handoff_markdown": render_handoff_markdown,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Follow-the-Sun On-Call Handoff Builder CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
