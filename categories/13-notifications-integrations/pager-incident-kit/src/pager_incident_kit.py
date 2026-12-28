"""Incident Pager & Postmortem Kit (superai-pager-incident-kit).

Pure Python 3.12 standard-library implementation providing SEV1-SEV4
incident classification, normalized timeline building, MTTA/MTTR/SLA
error-budget calculations, and status-page / blameless postmortem generation.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-pager-incident-kit"
DEFAULT_STATUS_URL = "https://status.example.test/incidents"
DEFAULT_RUNBOOK_BASE = "https://api.example.com/runbooks"

SEVERITY_POLICIES: dict[str, dict[str, Any]] = {
    "SEV1": {
        "label": "Critical Outage",
        "ack_sla_minutes": 5,
        "update_cadence_minutes": 15,
        "resolution_target_minutes": 60,
        "paging_channels": ["oncall-pager", "incident-bridge", "exec-sms-gateway"],
        "escalation_chain": ["primary-oncall", "incident-commander", "sre-director", "vp-engineering"],
        "status_page_required": True,
        "postmortem_required": True,
        "postmortem_due_hours": 24,
    },
    "SEV2": {
        "label": "Major Degradation",
        "ack_sla_minutes": 15,
        "update_cadence_minutes": 30,
        "resolution_target_minutes": 240,
        "paging_channels": ["oncall-pager", "incident-bridge", "engineering-feed"],
        "escalation_chain": ["primary-oncall", "secondary-oncall", "incident-commander"],
        "status_page_required": True,
        "postmortem_required": True,
        "postmortem_due_hours": 48,
    },
    "SEV3": {
        "label": "Minor / Localized Issue",
        "ack_sla_minutes": 60,
        "update_cadence_minutes": 120,
        "resolution_target_minutes": 1440,
        "paging_channels": ["team-triage-feed", "ticket-queue"],
        "escalation_chain": ["service-owner", "team-lead"],
        "status_page_required": False,
        "postmortem_required": False,
        "postmortem_due_hours": 120,
    },
    "SEV4": {
        "label": "Informational / Cosmetic",
        "ack_sla_minutes": 240,
        "update_cadence_minutes": 480,
        "resolution_target_minutes": 4320,
        "paging_channels": ["ticket-queue"],
        "escalation_chain": ["service-owner"],
        "status_page_required": False,
        "postmortem_required": False,
        "postmortem_due_hours": 0,
    },
}

SCOPE_SCORES: dict[str, int] = {
    "global": 40,
    "multi_region": 32,
    "single_region": 20,
    "single_tenant": 10,
    "internal": 5,
}

TIER_SCORES: dict[str, int] = {
    "tier0": 25,
    "tier1": 18,
    "tier2": 10,
    "tier3": 4,
}

PHASE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "detection": ("alert", "detect", "monitor", "pager", "alarm", "spike", "告警", "发现", "检测"),
    "triage": ("ack", "triage", "investigat", "join", "bridge", "assign", "确认", "排查", "定位"),
    "mitigation": ("rollback", "failover", "mitigat", "scale", "throttle", "drain", "回滚", "切换", "限流", "止血"),
    "resolution": ("resolv", "recover", "restor", "healthy", "close", "恢复", "解决", "关闭"),
    "communication": ("status", "update", "notify", "announce", "post", "公告", "通知", "同步"),
    "followup": ("postmortem", "action", "ticket", "followup", "review", "复盘", "改进"),
}

STATUS_LABELS: dict[str, dict[str, str]] = {
    "investigating": {
        "title_prefix": "Investigating",
        "summary_template": "We are actively investigating an issue affecting {service}.",
    },
    "identified": {
        "title_prefix": "Identified",
        "summary_template": "The root cause affecting {service} has been identified and mitigation is underway.",
    },
    "monitoring": {
        "title_prefix": "Monitoring",
        "summary_template": "A fix has been applied for {service} and we are monitoring recovery.",
    },
    "resolved": {
        "title_prefix": "Resolved",
        "summary_template": "The incident affecting {service} has been fully resolved.",
    },
}

SEVERITY_RANK: dict[str, int] = {"SEV1": 1, "SEV2": 2, "SEV3": 3, "SEV4": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_incident",
        "description": "Classify an incident into SEV1-SEV4 using an objective impact matrix and return paging, SLA, and escalation policies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short incident title."},
                "impact_scope": {
                    "type": "string",
                    "enum": ["global", "multi_region", "single_region", "single_tenant", "internal"],
                    "default": "single_region",
                },
                "affected_users_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 10},
                "revenue_impacting": {"type": "boolean", "default": False},
                "data_loss_risk": {"type": "boolean", "default": False},
                "security_breach": {"type": "boolean", "default": False},
                "workaround_available": {"type": "boolean", "default": True},
                "service_tier": {
                    "type": "string",
                    "enum": ["tier0", "tier1", "tier2", "tier3"],
                    "default": "tier1",
                },
                "degraded_regions": {"type": "array", "items": {"type": "string"}, "default": []},
                "symptoms": {"type": "array", "items": {"type": "string"}, "default": []},
                "service_name": {"type": "string", "default": "core-service"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "build_incident_timeline",
        "description": "Normalize, sort, deduplicate, and annotate incident events with phases, step gaps, and communication silence alerts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "timestamp": {"type": "string"},
                            "actor": {"type": "string"},
                            "message": {"type": "string"},
                            "phase": {"type": "string"},
                            "channel": {"type": "string"},
                        },
                        "required": ["timestamp", "message"],
                    },
                },
                "silence_threshold_minutes": {"type": "number", "minimum": 1, "default": 15},
            },
            "required": ["events"],
        },
    },
    {
        "name": "calculate_incident_metrics",
        "description": "Calculate MTTD, MTTA, MTTM, MTTR, downtime duration, SLA error-budget burn rate, and remaining budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "started_at": {"type": "string"},
                "detected_at": {"type": "string"},
                "acknowledged_at": {"type": "string"},
                "mitigated_at": {"type": "string"},
                "resolved_at": {"type": "string"},
                "sla_target_pct": {"type": "number", "exclusiveMinimum": 0, "maximum": 100, "default": 99.9},
                "window_days": {"type": "integer", "minimum": 1, "maximum": 365, "default": 30},
                "prior_downtime_minutes": {"type": "number", "minimum": 0, "default": 0},
                "severity": {"type": "string", "enum": ["SEV1", "SEV2", "SEV3", "SEV4"], "default": "SEV2"},
            },
            "required": ["started_at", "resolved_at"],
        },
    },
    {
        "name": "generate_postmortem_bundle",
        "description": "Generate an external status-page update and a structured blameless postmortem Markdown report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incident_id": {"type": "string"},
                "title": {"type": "string"},
                "service_name": {"type": "string", "default": "core-service"},
                "severity": {"type": "string", "enum": ["SEV1", "SEV2", "SEV3", "SEV4"], "default": "SEV2"},
                "status": {
                    "type": "string",
                    "enum": ["investigating", "identified", "monitoring", "resolved"],
                    "default": "resolved",
                },
                "commander": {"type": "string", "default": "oncall-ic"},
                "summary": {"type": "string", "default": ""},
                "root_cause": {"type": "string", "default": ""},
                "contributing_factors": {"type": "array", "items": {"type": "string"}, "default": []},
                "timeline_events": {"type": "array", "items": {"type": "object"}, "default": []},
                "metrics": {"type": "object", "default": {}},
                "went_well": {"type": "array", "items": {"type": "string"}, "default": []},
                "went_poorly": {"type": "array", "items": {"type": "string"}, "default": []},
                "action_items": {"type": "array", "items": {"type": "object"}, "default": []},
                "status_page_url": {"type": "string", "default": DEFAULT_STATUS_URL},
            },
            "required": ["incident_id", "title"],
        },
    },
]


def _parse_iso_utc(raw: str, field_name: str = "timestamp") -> datetime:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 string")
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 {field_name}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _infer_phase(message: str, explicit_phase: str | None = None) -> str:
    if explicit_phase and explicit_phase.strip():
        cleaned = explicit_phase.strip().lower()
        if cleaned in PHASE_KEYWORDS or cleaned == "general":
            return cleaned
    lowered = message.lower()
    for phase in ("resolution", "mitigation", "detection", "triage", "communication", "followup"):
        for word in PHASE_KEYWORDS[phase]:
            if word.isascii() and len(word) <= 4:
                if re.search(rf"\b{re.escape(word)}\w*", lowered):
                    return phase
            elif word in lowered:
                return phase
    return "general"


def _clamp_pct(value: float, field_name: str) -> float:
    num = float(value)
    if num < 0.0 or num > 100.0:
        raise ValueError(f"{field_name} must be between 0 and 100, got {num}")
    return num


def _make_runbook_url(service_name: str, severity: str) -> str:
    slug = "".join(ch if ch.isalnum() or ch == "-" else "-" for ch in service_name.lower()).strip("-")
    slug = slug or "core-service"
    return f"{DEFAULT_RUNBOOK_BASE}/{slug}/{severity.lower()}"


def classify_incident(
    title: str,
    impact_scope: str = "single_region",
    affected_users_pct: float = 10.0,
    revenue_impacting: bool = False,
    data_loss_risk: bool = False,
    security_breach: bool = False,
    workaround_available: bool = True,
    service_tier: str = "tier1",
    degraded_regions: list[str] | None = None,
    symptoms: list[str] | None = None,
    service_name: str = "core-service",
) -> dict[str, Any]:
    """Classify an incident into SEV1-SEV4 with rationale and response policy."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    scope_key = impact_scope.strip().lower()
    if scope_key not in SCOPE_SCORES:
        raise ValueError(f"Unsupported impact_scope: {impact_scope!r}")
    tier_key = service_tier.strip().lower()
    if tier_key not in TIER_SCORES:
        raise ValueError(f"Unsupported service_tier: {service_tier!r}")

    users_pct = _clamp_pct(affected_users_pct, "affected_users_pct")
    regions = [r.strip() for r in (degraded_regions or []) if isinstance(r, str) and r.strip()]
    symptom_list = [s.strip() for s in (symptoms or []) if isinstance(s, str) and s.strip()]

    score = 0
    reasons: list[str] = []

    scope_pts = SCOPE_SCORES[scope_key]
    score += scope_pts
    reasons.append(f"impact_scope={scope_key} (+{scope_pts})")

    tier_pts = TIER_SCORES[tier_key]
    score += tier_pts
    reasons.append(f"service_tier={tier_key} (+{tier_pts})")

    if users_pct >= 50:
        score += 30
        reasons.append(f"affected_users_pct={users_pct:.1f}% >= 50% (+30)")
    elif users_pct >= 20:
        score += 20
        reasons.append(f"affected_users_pct={users_pct:.1f}% >= 20% (+20)")
    elif users_pct >= 5:
        score += 10
        reasons.append(f"affected_users_pct={users_pct:.1f}% >= 5% (+10)")
    elif users_pct > 0:
        score += 4
        reasons.append(f"affected_users_pct={users_pct:.1f}% > 0% (+4)")

    if revenue_impacting:
        score += 20
        reasons.append("revenue_impacting (+20)")
    if not workaround_available:
        score += 15
        reasons.append("no_workaround_available (+15)")
    if len(regions) >= 3:
        score += 12
        reasons.append(f"degraded_regions={len(regions)} >= 3 (+12)")
    elif len(regions) >= 2:
        score += 6
        reasons.append(f"degraded_regions={len(regions)} >= 2 (+6)")

    hard_override = False
    if data_loss_risk:
        score = max(score, 95)
        hard_override = True
        reasons.append("data_loss_risk override -> SEV1 floor")
    if security_breach:
        score = max(score, 100)
        hard_override = True
        reasons.append("security_breach override -> SEV1 floor")

    score = min(score, 120)
    if hard_override or score >= 85:
        severity = "SEV1"
    elif score >= 60:
        severity = "SEV2"
    elif score >= 35:
        severity = "SEV3"
    else:
        severity = "SEV4"

    policy = dict(SEVERITY_POLICIES[severity])
    digest = hashlib.sha256(f"{title.strip()}|{service_name}|{severity}".encode("utf-8")).hexdigest()[:8].upper()
    return {
        "incident_key": f"INC-{digest}",
        "title": title.strip(),
        "service_name": service_name.strip() or "core-service",
        "severity": severity,
        "severity_label": policy["label"],
        "score": score,
        "hard_override": hard_override,
        "reasons": reasons,
        "symptoms": symptom_list,
        "degraded_regions": regions,
        "policy": policy,
        "runbook_url": _make_runbook_url(service_name, severity),
    }


def build_incident_timeline(
    events: list[dict[str, Any]],
    silence_threshold_minutes: float = 15.0,
) -> dict[str, Any]:
    """Normalize, sort, deduplicate, and annotate incident timeline events."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    threshold = float(silence_threshold_minutes)
    if threshold <= 0:
        raise ValueError("silence_threshold_minutes must be positive")

    parsed: list[tuple[datetime, dict[str, Any]]] = []
    seen_keys: set[tuple[str, str, str]] = set()
    duplicates_removed = 0

    for idx, item in enumerate(events):
        if not isinstance(item, dict):
            raise ValueError(f"events[{idx}] must be an object")
        dt = _parse_iso_utc(item.get("timestamp", ""), f"events[{idx}].timestamp")
        message = str(item.get("message", "")).strip()
        if not message:
            raise ValueError(f"events[{idx}].message must be non-empty")
        actor = str(item.get("actor", "system")).strip() or "system"
        channel = str(item.get("channel", "incident-log")).strip() or "incident-log"
        phase = _infer_phase(message, item.get("phase"))

        dedup_key = (_format_utc(dt), actor.lower(), message.lower())
        if dedup_key in seen_keys:
            duplicates_removed += 1
            continue
        seen_keys.add(dedup_key)
        parsed.append(
            (
                dt,
                {
                    "timestamp": _format_utc(dt),
                    "actor": actor,
                    "message": message,
                    "phase": phase,
                    "channel": channel,
                },
            )
        )

    parsed.sort(key=lambda pair: (pair[0], pair[1]["phase"], pair[1]["actor"]))

    normalized: list[dict[str, Any]] = []
    silence_alerts: list[dict[str, Any]] = []
    phase_counts: dict[str, int] = {}

    prev_dt: datetime | None = None
    start_dt = parsed[0][0] if parsed else None
    for seq, (dt, record) in enumerate(parsed, start=1):
        elapsed = round((dt - start_dt).total_seconds() / 60.0, 2) if start_dt else 0.0
        gap = round((dt - prev_dt).total_seconds() / 60.0, 2) if prev_dt else 0.0
        if prev_dt is not None and gap > threshold:
            silence_alerts.append(
                {
                    "from_timestamp": _format_utc(prev_dt),
                    "to_timestamp": _format_utc(dt),
                    "gap_minutes": gap,
                    "threshold_minutes": threshold,
                }
            )
        entry = {
            "seq": seq,
            **record,
            "elapsed_minutes": elapsed,
            "gap_from_prev_minutes": gap,
        }
        normalized.append(entry)
        phase_counts[record["phase"]] = phase_counts.get(record["phase"], 0) + 1
        prev_dt = dt

    total_span = round((parsed[-1][0] - parsed[0][0]).total_seconds() / 60.0, 2) if len(parsed) >= 2 else 0.0
    markdown_lines = [
        "| # | Time (UTC) | Phase | Actor | Event | +Gap (m) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for entry in normalized:
        safe_msg = entry["message"].replace("|", "/")
        markdown_lines.append(
            f"| {entry['seq']} | {entry['timestamp']} | {entry['phase']} | "
            f"{entry['actor']} | {safe_msg} | {entry['gap_from_prev_minutes']:.1f} |"
        )

    return {
        "event_count": len(normalized),
        "duplicates_removed": duplicates_removed,
        "total_span_minutes": total_span,
        "phase_counts": phase_counts,
        "silence_alerts": silence_alerts,
        "events": normalized,
        "markdown_table": "\n".join(markdown_lines),
    }


def _diff_minutes(start: datetime, end: datetime, label: str) -> float:
    delta = (end - start).total_seconds() / 60.0
    if delta < 0:
        raise ValueError(f"{label} cannot be negative ({_format_utc(end)} < {_format_utc(start)})")
    return round(delta, 2)


def calculate_incident_metrics(
    started_at: str,
    resolved_at: str,
    detected_at: str | None = None,
    acknowledged_at: str | None = None,
    mitigated_at: str | None = None,
    sla_target_pct: float = 99.9,
    window_days: int = 30,
    prior_downtime_minutes: float = 0.0,
    severity: str = "SEV2",
) -> dict[str, Any]:
    """Calculate MTTD, MTTA, MTTM, MTTR, and SLA error-budget burn metrics."""
    start_dt = _parse_iso_utc(started_at, "started_at")
    resolved_dt = _parse_iso_utc(resolved_at, "resolved_at")
    sev = severity.strip().upper()
    if sev not in SEVERITY_POLICIES:
        raise ValueError(f"Unsupported severity: {severity!r}")

    sla_pct = float(sla_target_pct)
    if sla_pct <= 0.0 or sla_pct > 100.0:
        raise ValueError(f"sla_target_pct must be in (0, 100], got {sla_pct}")
    days = int(window_days)
    if days < 1 or days > 365:
        raise ValueError(f"window_days must be between 1 and 365, got {days}")
    prior_down = float(prior_downtime_minutes)
    if prior_down < 0:
        raise ValueError("prior_downtime_minutes cannot be negative")

    mttr_min = _diff_minutes(start_dt, resolved_dt, "MTTR")

    mttd_min: float | None = None
    if detected_at:
        det_dt = _parse_iso_utc(detected_at, "detected_at")
        mttd_min = _diff_minutes(start_dt, det_dt, "MTTD")
    else:
        det_dt = start_dt

    mtta_min: float | None = None
    if acknowledged_at:
        ack_dt = _parse_iso_utc(acknowledged_at, "acknowledged_at")
        mtta_min = _diff_minutes(det_dt, ack_dt, "MTTA")

    mttm_min: float | None = None
    if mitigated_at:
        mit_dt = _parse_iso_utc(mitigated_at, "mitigated_at")
        mttm_min = _diff_minutes(start_dt, mit_dt, "MTTM")

    window_minutes = float(days * 1440)
    error_budget_minutes = round(window_minutes * (100.0 - sla_pct) / 100.0, 2)
    cumulative_downtime = round(prior_downtime_minutes + mttr_min, 2)
    effective_availability = round(max(0.0, (window_minutes - cumulative_downtime) / window_minutes * 100.0), 5)

    if error_budget_minutes > 0:
        incident_budget_pct = round(mttr_min / error_budget_minutes * 100.0, 2)
        total_budget_used_pct = round(cumulative_downtime / error_budget_minutes * 100.0, 2)
        remaining_budget_minutes = round(error_budget_minutes - cumulative_downtime, 2)
        burn_rate = round(total_budget_used_pct / 100.0, 2)
    else:
        incident_budget_pct = 100.0 if mttr_min > 0 else 0.0
        total_budget_used_pct = 100.0 if cumulative_downtime > 0 else 0.0
        remaining_budget_minutes = -cumulative_downtime
        burn_rate = float("inf") if cumulative_downtime > 0 else 0.0

    policy = SEVERITY_POLICIES[sev]
    ack_sla_met = None if mtta_min is None else (mtta_min <= policy["ack_sla_minutes"])
    mttr_sla_met = mttr_min <= policy["resolution_target_minutes"]
    budget_breached = remaining_budget_minutes < 0

    return {
        "severity": sev,
        "window_days": days,
        "window_minutes": window_minutes,
        "sla_target_pct": sla_pct,
        "effective_availability_pct": effective_availability,
        "mttd_minutes": mttd_min,
        "mtta_minutes": mtta_min,
        "mttm_minutes": mttm_min,
        "mttr_minutes": mttr_min,
        "error_budget_minutes": error_budget_minutes,
        "prior_downtime_minutes": prior_down,
        "cumulative_downtime_minutes": cumulative_downtime,
        "incident_budget_consumed_pct": incident_budget_pct,
        "total_budget_consumed_pct": total_budget_used_pct,
        "remaining_budget_minutes": remaining_budget_minutes,
        "burn_rate": burn_rate if burn_rate != float("inf") else None,
        "budget_breached": budget_breached,
        "ack_sla_target_minutes": policy["ack_sla_minutes"],
        "ack_sla_met": ack_sla_met,
        "resolution_target_minutes": policy["resolution_target_minutes"],
        "resolution_sla_met": mttr_sla_met,
    }


def _render_status_page_update(
    incident_id: str,
    title: str,
    service_name: str,
    severity: str,
    status: str,
    summary: str,
    status_page_url: str,
) -> dict[str, Any]:
    meta = STATUS_LABELS[status]
    headline = f"[{meta['title_prefix']}] {title} ({severity})"
    body = summary.strip() if summary.strip() else meta["summary_template"].format(service=service_name)
    url = f"{status_page_url.rstrip('/')}/{incident_id.lower()}"
    lines = [
        headline,
        f"Service: {service_name}",
        f"Incident ID: {incident_id}",
        f"Status: {status.upper()}",
        "",
        body,
        "",
        f"Live updates: {url}",
    ]
    return {
        "headline": headline,
        "status": status,
        "url": url,
        "text": "\n".join(lines),
    }


def _format_bullets(items: list[str], placeholder: str) -> list[str]:
    cleaned = [str(item).strip() for item in items if str(item).strip()]
    if not cleaned:
        return [f"- {placeholder}"]
    return [f"- {item}" for item in cleaned]


def generate_postmortem_bundle(
    incident_id: str,
    title: str,
    service_name: str = "core-service",
    severity: str = "SEV2",
    status: str = "resolved",
    commander: str = "oncall-ic",
    summary: str = "",
    root_cause: str = "",
    contributing_factors: list[str] | None = None,
    timeline_events: list[dict[str, Any]] | None = None,
    metrics: dict[str, Any] | None = None,
    went_well: list[str] | None = None,
    went_poorly: list[str] | None = None,
    action_items: list[dict[str, Any]] | None = None,
    status_page_url: str = DEFAULT_STATUS_URL,
) -> dict[str, Any]:
    """Generate a status-page update and blameless postmortem Markdown bundle."""
    inc_id = incident_id.strip()
    inc_title = title.strip()
    if not inc_id or not inc_title:
        raise ValueError("incident_id and title must be non-empty strings")
    sev = severity.strip().upper()
    if sev not in SEVERITY_POLICIES:
        raise ValueError(f"Unsupported severity: {severity!r}")
    stat = status.strip().lower()
    if stat not in STATUS_LABELS:
        raise ValueError(f"Unsupported status: {status!r}")

    status_update = _render_status_page_update(
        inc_id, inc_title, service_name, sev, stat, summary, status_page_url
    )

    timeline_result = build_incident_timeline(timeline_events or [])
    metric_map = metrics or {}
    policy = SEVERITY_POLICIES[sev]

    md: list[str] = [
        f"# Postmortem: {inc_id} — {inc_title}",
        "",
        "> Blameless Review: Focus on systems, tooling, and process improvements rather than individuals.",
        "",
        "## Metadata",
        "",
        f"- **Incident ID**: {inc_id}",
        f"- **Service**: {service_name}",
        f"- **Severity**: {sev} ({policy['label']})",
        f"- **Status**: {stat.upper()}",
        f"- **Incident Commander**: {commander}",
        f"- **Status Page**: {status_update['url']}",
        f"- **Runbook**: {_make_runbook_url(service_name, sev)}",
        "",
        "## Executive Summary",
        "",
        summary.strip() or f"{service_name} experienced a {sev} incident ({inc_title}).",
        "",
        "## Metrics & SLA Impact",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| MTTD (min) | {metric_map.get('mttd_minutes', 'N/A')} |",
        f"| MTTA (min) | {metric_map.get('mtta_minutes', 'N/A')} |",
        f"| MTTM (min) | {metric_map.get('mttm_minutes', 'N/A')} |",
        f"| MTTR (min) | {metric_map.get('mttr_minutes', 'N/A')} |",
        f"| Budget Consumed (%) | {metric_map.get('incident_budget_consumed_pct', 'N/A')} |",
        f"| Remaining Budget (min) | {metric_map.get('remaining_budget_minutes', 'N/A')} |",
        "",
        "## Root Cause & Contributing Factors",
        "",
        root_cause.strip() or "Root cause analysis is in progress.",
        "",
        "### Contributing Factors",
        *_format_bullets(contributing_factors or [], "No additional contributing factors recorded."),
        "",
        "## Timeline (UTC)",
        "",
        timeline_result["markdown_table"] if timeline_result["event_count"] else "_No timeline events recorded._",
        "",
    ]

    if timeline_result["silence_alerts"]:
        md.append("### Communication Silence Gaps")
        for alert in timeline_result["silence_alerts"]:
            md.append(
                f"- Gap of {alert['gap_minutes']:.1f}m between "
                f"{alert['from_timestamp']} and {alert['to_timestamp']}"
            )
        md.append("")

    md.extend(
        [
            "## What Went Well",
            *_format_bullets(went_well or [], "To be populated during review."),
            "",
            "## Where We Got Lucky / What Went Poorly",
            *_format_bullets(went_poorly or [], "To be populated during review."),
            "",
            "## Action Items",
            "",
            "| ID | Priority | Owner | Task | Due |",
            "| --- | --- | --- | --- | --- |",
        ]
    )

    items = action_items or []
    if items:
        for idx, item in enumerate(items, start=1):
            aid = str(item.get("id", f"AI-{idx:02d}")).strip()
            prio = str(item.get("priority", "P1")).strip().upper()
            owner = str(item.get("owner", "unassigned")).strip()
            task = str(item.get("task", "")).strip().replace("|", "/")
            due = str(item.get("due", "TBD")).strip()
            md.append(f"| {aid} | {prio} | {owner} | {task} | {due} |")
    else:
        md.append("| AI-01 | P1 | unassigned | Define preventive follow-up actions | TBD |")

    return {
        "incident_id": inc_id,
        "severity": sev,
        "status_page_update": status_update,
        "postmortem_markdown": "\n".join(md),
        "action_item_count": len(items),
        "timeline_event_count": timeline_result["event_count"],
        "silence_alert_count": len(timeline_result["silence_alerts"]),
        "postmortem_due_hours": policy["postmortem_due_hours"],
    }


TOOL_HANDLERS = {
    "classify_incident": classify_incident,
    "build_incident_timeline": build_incident_timeline,
    "calculate_incident_metrics": calculate_incident_metrics,
    "generate_postmortem_bundle": generate_postmortem_bundle,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name with validated keyword arguments."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    handler = TOOL_HANDLERS[name]
    result = handler(**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Incident Pager & Postmortem Kit CLI")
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
