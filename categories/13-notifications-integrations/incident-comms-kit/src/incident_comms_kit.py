"""Crisis Comms & Stakeholder Update Composer (superai-incident-comms-kit).

Pure Python 3.12 standard-library module for generating audience-tailored
incident communications (executive, customer, engineering, legal), stripping
internal jargon, planning severity SLA cadences, and summarizing timelines.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-incident-comms-kit"
DEFAULT_STATUS_URL = "https://status.example.test/incidents"

CADENCE_MINUTES: dict[str, dict[str, Any]] = {
    "SEV1": {"initial_minutes": 10, "interval_minutes": 15, "channels": ["status-page", "exec-brief", "legal-notify", "eng-bridge"]},
    "SEV2": {"initial_minutes": 15, "interval_minutes": 30, "channels": ["status-page", "exec-brief", "eng-bridge"]},
    "SEV3": {"initial_minutes": 60, "interval_minutes": 120, "channels": ["eng-feed", "ticket-queue"]},
    "SEV4": {"initial_minutes": 240, "interval_minutes": 480, "channels": ["ticket-queue"]},
}

JARGON_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (r"\bOOMKilled\b", "memory exhaustion"),
    (r"\bk8s\b", "cloud runtime"),
    (r"\bpod(s)?\b", "service instance"),
    (r"\b5xx\b", "server errors"),
    (r"\b502\b|\b503\b|\b504\b", "temporary service unavailability"),
    (r"\bdeadlock\b", "database contention"),
    (r"\bfailover\b", "recovery switchover"),
    (r"\bcircuit breaker\b", "protective traffic safeguard"),
    (r"\bhotfix\b", "targeted fix"),
    (r"\brollback\b", "reversion to the previous stable version"),
    (r"\bthundering herd\b", "heavy retry traffic"),
    (r"\bp99\b", "slowest response times"),
    (r"\bTTL\b", "cache expiry window"),
)

STATUS_PHRASES: dict[str, str] = {
    "investigating": "We are actively investigating the issue.",
    "identified": "We have identified the underlying cause and are applying a fix.",
    "monitoring": "A fix has been deployed and we are monitoring service stability.",
    "resolved": "The issue has been resolved and services are operating normally.",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "strip_internal_jargon",
        "description": "Replace internal engineering/SRE jargon with plain language suitable for external communications.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "extra_replacements": {"type": "object", "default": {}},
            },
            "required": ["text"],
        },
    },
    {
        "name": "compose_stakeholder_updates",
        "description": "Generate audience-tailored updates for executive, customer, engineering, and legal stakeholders.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incident_id": {"type": "string"},
                "title": {"type": "string"},
                "severity": {"type": "string", "enum": ["SEV1", "SEV2", "SEV3", "SEV4"], "default": "SEV2"},
                "status": {"type": "string", "enum": list(STATUS_PHRASES.keys()), "default": "investigating"},
                "service_name": {"type": "string", "default": "core platform"},
                "technical_notes": {"type": "string", "default": ""},
                "customer_impact": {"type": "string", "default": ""},
                "data_exposure": {"type": "boolean", "default": False},
                "eta_minutes": {"type": "integer", "minimum": 0},
                "status_page_url": {"type": "string", "default": DEFAULT_STATUS_URL},
            },
            "required": ["incident_id", "title"],
        },
    },
    {
        "name": "plan_comms_cadence",
        "description": "Compute SLA-aligned communication update timestamps for SEV1-SEV4 incidents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "severity": {"type": "string", "enum": ["SEV1", "SEV2", "SEV3", "SEV4"], "default": "SEV2"},
                "started_at": {"type": "string"},
                "duration_minutes": {"type": "integer", "minimum": 15, "maximum": 1440, "default": 120},
            },
            "required": ["started_at"],
        },
    },
    {
        "name": "summarize_comms_timeline",
        "description": "Summarize chronological incident communications into a concise briefing and status transition log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "updates": {"type": "array", "items": {"type": "object"}},
                "max_chars": {"type": "integer", "minimum": 80, "default": 800},
            },
            "required": ["updates"],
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


def strip_internal_jargon(
    text: str,
    extra_replacements: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Replace internal SRE/infra jargon with customer-friendly phrasing."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    cleaned = text
    applied: list[str] = []

    for pattern, replacement in JARGON_REPLACEMENTS:
        new_text, count = re.subn(pattern, replacement, cleaned, flags=re.IGNORECASE)
        if count > 0:
            cleaned = new_text
            applied.append(f"{pattern}->{replacement} ({count})")

    for term, replacement in (extra_replacements or {}).items():
        src = str(term).strip()
        if not src:
            continue
        pat = rf"\b{re.escape(src)}\b"
        new_text, count = re.subn(pat, str(replacement), cleaned, flags=re.IGNORECASE)
        if count > 0:
            cleaned = new_text
            applied.append(f"{src}->{replacement} ({count})")

    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return {
        "original": text,
        "cleaned": cleaned,
        "replacement_count": len(applied),
        "replacements": applied,
    }


def compose_stakeholder_updates(
    incident_id: str,
    title: str,
    severity: str = "SEV2",
    status: str = "investigating",
    service_name: str = "core platform",
    technical_notes: str = "",
    customer_impact: str = "",
    data_exposure: bool = False,
    eta_minutes: int | None = None,
    status_page_url: str = DEFAULT_STATUS_URL,
) -> dict[str, Any]:
    """Compose tailored incident updates for four stakeholder audiences."""
    inc_id = str(incident_id).strip()
    inc_title = str(title).strip()
    if not inc_id or not inc_title:
        raise ValueError("incident_id and title must be non-empty")
    sev = str(severity).strip().upper()
    if sev not in CADENCE_MINUTES:
        raise ValueError(f"Unsupported severity: {severity!r}")
    stat = str(status).strip().lower()
    if stat not in STATUS_PHRASES:
        raise ValueError(f"Unsupported status: {status!r}")
    base = str(status_page_url or DEFAULT_STATUS_URL).strip().rstrip("/")
    if not (base.lower().startswith("https://") or base.lower().startswith("http://")):
        raise ValueError(f"Unsupported status_page_url scheme: {status_page_url!r}")

    link = f"{base}/{inc_id.lower()}"
    cadence = CADENCE_MINUTES[sev]
    plain_notes = strip_internal_jargon(technical_notes)["cleaned"] if technical_notes else ""
    impact_line = customer_impact.strip() or f"Some users may experience issues accessing {service_name}."
    eta_line = f"Next update within {cadence['interval_minutes']} minutes."
    if eta_minutes is not None:
        eta_line = f"Estimated stabilization in ~{int(eta_minutes)} minutes; {eta_line}"

    customer_body = "\n".join(
        [
            f"[{stat.upper()}] {inc_title}",
            impact_line,
            STATUS_PHRASES[stat],
            eta_line,
            f"Updates: {link}",
        ]
    )
    exec_body = "\n".join(
        [
            f"{sev} Brief — {inc_id}: {inc_title} ({stat.upper()})",
            f"Service: {service_name} | Data Exposure: {'YES' if data_exposure else 'NO'}",
            f"Business Impact: {impact_line}",
            f"Summary: {plain_notes or STATUS_PHRASES[stat]}",
            f"Cadence: every {cadence['interval_minutes']}m | Status: {link}",
        ]
    )
    eng_body = "\n".join(
        [
            f"[{sev}][{stat.upper()}] {inc_id} — {inc_title}",
            f"Service: {service_name}",
            f"Technical Notes: {technical_notes.strip() or 'Triage in progress.'}",
            f"Update Interval: {cadence['interval_minutes']}m | Channels: {', '.join(cadence['channels'])}",
        ]
    )
    legal_risk = "ESCALATE IMMEDIATELY — potential regulatory notification window." if (data_exposure or sev == "SEV1") else "Monitor only — no personal-data exposure indicated."
    legal_body = "\n".join(
        [
            f"Compliance Notice — {inc_id} ({sev} / {stat.upper()})",
            f"Data Exposure Flag: {'TRUE' if data_exposure else 'FALSE'}",
            f"Assessment: {legal_risk}",
            f"Plain Summary: {plain_notes or impact_line}",
            f"Reference: {link}",
        ]
    )

    return {
        "incident_id": inc_id,
        "severity": sev,
        "status": stat,
        "legal_escalation_required": bool(data_exposure or sev == "SEV1"),
        "update_interval_minutes": cadence["interval_minutes"],
        "status_url": link,
        "updates": {
            "customer": customer_body,
            "executive": exec_body,
            "engineering": eng_body,
            "legal": legal_body,
        },
    }


def plan_comms_cadence(
    started_at: str,
    severity: str = "SEV2",
    duration_minutes: int = 120,
) -> dict[str, Any]:
    """Build an SLA-aligned update schedule for an incident window."""
    sev = str(severity).strip().upper()
    if sev not in CADENCE_MINUTES:
        raise ValueError(f"Unsupported severity: {severity!r}")
    dur = int(duration_minutes)
    if dur < 15 or dur > 1440:
        raise ValueError("duration_minutes must be between 15 and 1440")
    start_dt = _parse_iso_utc(started_at, "started_at")
    policy = CADENCE_MINUTES[sev]

    slots: list[dict[str, Any]] = []
    offset = policy["initial_minutes"]
    seq = 1
    while offset <= dur:
        slot_dt = start_dt + timedelta(minutes=offset)
        slots.append(
            {
                "update_number": seq,
                "offset_minutes": offset,
                "timestamp": _fmt_utc(slot_dt),
                "kind": "initial_notice" if seq == 1 else "progress_update",
            }
        )
        offset += policy["interval_minutes"]
        seq += 1

    return {
        "severity": sev,
        "started_at": _fmt_utc(start_dt),
        "interval_minutes": policy["interval_minutes"],
        "channels": list(policy["channels"]),
        "scheduled_update_count": len(slots),
        "schedule": slots,
    }


def summarize_comms_timeline(
    updates: list[dict[str, Any]],
    max_chars: int = 800,
) -> dict[str, Any]:
    """Summarize chronological incident updates into a concise briefing."""
    if not isinstance(updates, list):
        raise ValueError("updates must be a list")
    cap = int(max_chars)
    if cap < 80:
        raise ValueError("max_chars must be >= 80")

    parsed: list[tuple[datetime, dict[str, str]]] = []
    for idx, raw in enumerate(updates):
        if not isinstance(raw, dict):
            raise ValueError(f"updates[{idx}] must be an object")
        dt = _parse_iso_utc(raw.get("timestamp", ""), f"updates[{idx}].timestamp")
        msg = strip_internal_jargon(str(raw.get("message", "")).strip())["cleaned"]
        stat = str(raw.get("status", "update")).strip().lower()
        parsed.append((dt, {"timestamp": _fmt_utc(dt), "status": stat, "message": msg}))

    parsed.sort(key=lambda pair: pair[0])
    transitions = [f"{r['status'].upper()}@{r['timestamp']}" for _, r in parsed]
    lines = [f"- [{r['timestamp']}] {r['status'].upper()}: {r['message']}" for _, r in parsed]
    text = "\n".join(lines)
    truncated = False
    if len(text) > cap:
        text = text[: cap - 3].rstrip() + "..."
        truncated = True

    span = round((parsed[-1][0] - parsed[0][0]).total_seconds() / 60.0, 1) if len(parsed) >= 2 else 0.0
    return {
        "update_count": len(parsed),
        "span_minutes": span,
        "status_transitions": transitions,
        "truncated": truncated,
        "summary": text,
    }


TOOL_HANDLERS = {
    "strip_internal_jargon": strip_internal_jargon,
    "compose_stakeholder_updates": compose_stakeholder_updates,
    "plan_comms_cadence": plan_comms_cadence,
    "summarize_comms_timeline": summarize_comms_timeline,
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
    parser = argparse.ArgumentParser(description="Crisis Comms & Stakeholder Update Composer CLI")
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
