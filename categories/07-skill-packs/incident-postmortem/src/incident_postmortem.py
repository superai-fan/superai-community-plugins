"""Pure-stdlib blameless SRE incident postmortem generator and auditor."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-incident-postmortem"

_ISO_LINE_RE = re.compile(
    r"^\s*[-*]?\s*(?:\*\*)?(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)(?:\*\*)?\s*(?:[-|:]\s*)?(?:\[([A-Za-z_ -]+)\]\s*)?(.+?)\s*$"
)
_TIME_ONLY_RE = re.compile(
    r"^\s*[-*]?\s*(?:\*\*)?(\d{2}:\d{2}(?::\d{2})?)(?:\*\*)?\s*(?:[-|:]\s*)?(?:\[([A-Za-z_ -]+)\]\s*)?(.+?)\s*$"
)
_MD_TASK_RE = re.compile(r"^\s*[-*]\s*\[([ xX])\]\s*(.+?)\s*$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_OWNER_RE = re.compile(r"@([A-Za-z0-9_.-]+)")
_PRIORITY_RE = re.compile(r"\b(P[0-3])\b", re.IGNORECASE)
_DATE_TOKEN_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

_VALID_PRIORITIES = ("P0", "P1", "P2", "P3")
_PRIORITY_ALIASES = {"critical": "P0", "high": "P1", "medium": "P2", "low": "P3"}
_VALID_ACTION_TYPES = ("prevent", "detect", "mitigate", "process")

_SEVERITY_TARGETS: dict[str, dict[str, float]] = {
    "SEV0": {"mttd_min": 5.0, "mtta_min": 5.0, "mttr_min": 30.0},
    "SEV1": {"mttd_min": 10.0, "mtta_min": 10.0, "mttr_min": 60.0},
    "SEV2": {"mttd_min": 30.0, "mtta_min": 30.0, "mttr_min": 240.0},
    "SEV3": {"mttd_min": 60.0, "mtta_min": 120.0, "mttr_min": 1440.0},
}

_STAGE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "started": ("start", "began", "begin", "impact started", "outage began", "faulty", "regression introduced", "trigger"),
    "detected": ("detect", "alert", "paged", "alarm", "spike", "noticed", "monitor"),
    "acknowledged": ("ack", "acknowledg", "on-call joined", "triage started", "responded", "incident declared"),
    "mitigated": ("mitigat", "rollback", "rolled back", "failover", "disabled flag", "restarted", "stabilized", "restored traffic"),
    "resolved": ("resolv", "all clear", "baseline", "recovered", "incident closed", "normal latency"),
}

_ROOT_CAUSE_PATTERNS: dict[str, tuple[str, ...]] = {
    "configuration": ("config", "flag", "yaml", "toml", "setting", "misconfig", "rate-limit", "rate limit", "timeout"),
    "deployment": ("deploy", "release", "rollout", "canary", "rollback", "migration", "build", "version"),
    "capacity": ("oom", "memory", "cpu", "quota", "capacity", "exhaust", "overload", "traffic spike", "disk full"),
    "dependency": ("upstream", "downstream", "third-party", "vendor", "dns", "tls", "cert", "database", "cache", "queue"),
    "data": ("corrupt", "schema", "null", "encoding", "bad payload", "poison", "duplicate"),
    "observability": ("blind spot", "no alert", "missing metric", "stale dashboard", "silent failure", "unmonitored"),
    "security": ("unauthorized", "ddos", "abuse", "expired key", "permission", "acl"),
    "process": ("runbook", "handoff", "approval", "change freeze", "review", "documentation"),
}

_BLAME_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bhuman error\b", "Replace with the systemic gap that allowed an unintended input or step."),
    (r"\bforgot to\b", "Describe the missing automated check or reminder mechanism."),
    (r"\bcareless(?:ly)?\b", "Describe workflow friction, ambiguity, or missing guardrails."),
    (r"\bshould have known\b", "Describe what signal, alert, or documentation was absent."),
    (r"\bstupid mistake\b", "Remove judgmental wording and describe the technical trigger neutrally."),
    (r"\bfault of\b", "Attribute outcomes to system conditions rather than individuals."),
    (r"\bblam(?:e|ed|ing)\b", "Keep postmortem wording neutral and focused on resilience."),
    (r"\bnegligen(?:t|ce)\b", "Focus on control gaps and missing verification gates."),
)

_WHY_PROMPTS: dict[str, list[str]] = {
    "configuration": [
        "Why did the invalid or risky configuration take effect?",
        "Why did pre-flight schema or range validation not reject it?",
        "Why was the change not staged through a canary or progressive rollout?",
        "Why did automated rollback or safe defaults not bound the blast radius?",
        "What platform guardrail would prevent this class of config drift?",
    ],
    "deployment": [
        "Why did the faulty release reach production traffic?",
        "Why did automated tests or staging checks miss the regression?",
        "Why did canary health gates fail to halt the rollout?",
        "Why was rollback or feature-flag disablement not triggered earlier?",
        "What release pipeline invariant should enforce safety going forward?",
    ],
    "capacity": [
        "Why did the resource hit saturation or exhaustion?",
        "Why did autoscaling or load shedding not absorb the demand?",
        "Why did capacity forecasts or alerts not provide earlier lead time?",
        "Why did backpressure not isolate downstream dependencies?",
        "What architectural limit or quota policy needs to be revisited?",
    ],
    "dependency": [
        "Why did the dependency failure cascade into user-visible impact?",
        "Why were timeouts, retries, or circuit breakers insufficient?",
        "Why was no fallback or degraded mode available?",
        "Why did dependency health signals not trigger faster isolation?",
        "What resilience contract should govern this integration?",
    ],
    "data": [
        "Why did unexpected or malformed data break the processing path?",
        "Why did input validation or contract checks accept the payload?",
        "Why did the consumer lack safe isolation or dead-letter handling?",
        "Why was data integrity drift not caught by automated checks?",
        "What schema governance or replay safeguard is missing?",
    ],
    "observability": [
        "Why was the failure mode not detected promptly?",
        "Why were key user-facing SLIs not alerted with actionable thresholds?",
        "Why did existing dashboards omit the critical signal?",
        "Why was alert routing or runbook linkage unclear during triage?",
        "What observability invariant should cover this service path?",
    ],
    "security": [
        "Why did the control or credential fail to protect the service?",
        "Why did automated rotation or policy checks not catch the issue?",
        "Why was least-privilege containment insufficient to limit impact?",
        "Why was anomalous behavior not flagged earlier?",
        "What automated security control closes this gap permanently?",
    ],
    "process": [
        "Why did the operational procedure fail to prevent or contain impact?",
        "Why did the runbook or checklist omit this scenario?",
        "Why was coordination or escalation ambiguous during response?",
        "Why was this manual step not automated or peer-verified?",
        "What repeatable mechanism replaces reliance on memory?",
    ],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_timeline",
        "description": "Parse raw timestamped timeline text into sorted events and detected milestones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Multiline timeline entries."},
                "reference_date": {"type": "string", "description": "Optional YYYY-MM-DD for HH:MM-only lines."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "compute_metrics",
        "description": "Compute MTTD, MTTA, TTM, MTTR, duration, and SLA breach flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "milestones": {"type": "object"},
                "severity": {"type": "string", "enum": ["SEV0", "SEV1", "SEV2", "SEV3"]},
                "sla_minutes": {"type": "number"},
            },
        },
    },
    {
        "name": "scaffold_five_whys",
        "description": "Classify root-cause category, audit blameless wording, and scaffold 5-Whys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "symptoms": {"type": "string"},
                "whys": {"type": "array", "items": {"type": "string"}},
                "contributing_factors": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["summary"],
        },
    },
    {
        "name": "validate_action_items",
        "description": "Validate action items for owner, priority, due date, type, and overdue status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "severity": {"type": "string", "enum": ["SEV0", "SEV1", "SEV2", "SEV3"]},
                "reference_date": {"type": "string"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "render_postmortem",
        "description": "Score completeness and render a blameless Markdown incident postmortem.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incident": {"type": "object"},
                "timeline_text": {"type": "string"},
                "events": {"type": "array", "items": {"type": "object"}},
                "whys": {"type": "array", "items": {"type": "string"}},
                "contributing_factors": {"type": "array", "items": {"type": "string"}},
                "action_items": {"type": "array"},
                "went_well": {"type": "array", "items": {"type": "string"}},
                "lessons_learned": {"type": "array", "items": {"type": "string"}},
                "reference_date": {"type": "string"},
            },
            "required": ["incident"],
        },
    },
]


def _parse_ts(raw: str, reference_date: str | None = None) -> datetime:
    cleaned = raw.strip().replace(" ", "T")
    if re.match(r"^\d{2}:\d{2}(?::\d{2})?$", cleaned):
        base = reference_date or "1970-01-01"
        if not _ISO_DATE_RE.match(base):
            raise ValueError(f"Invalid reference_date: {base}")
        if len(cleaned) == 5:
            cleaned += ":00"
        cleaned = f"{base}T{cleaned}Z"
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    elif re.search(r"[+-]\d{4}$", cleaned):
        cleaned = cleaned[:-2] + ":" + cleaned[-2:]
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _infer_stage(tag: str | None, message: str) -> str:
    if tag:
        norm = tag.strip().lower().replace("-", "_").replace(" ", "_")
        aliases = {
            "start": "started",
            "started": "started",
            "detect": "detected",
            "detected": "detected",
            "alert": "detected",
            "ack": "acknowledged",
            "acknowledged": "acknowledged",
            "mitigate": "mitigated",
            "mitigated": "mitigated",
            "resolve": "resolved",
            "resolved": "resolved",
        }
        if norm in aliases:
            return aliases[norm]
        return norm
    lower = message.lower()
    for stage in ("started", "detected", "acknowledged", "mitigated", "resolved"):
        if any(kw in lower for kw in _STAGE_KEYWORDS[stage]):
            return stage
    return "update"


def _scan_blame(text: str) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    if not text:
        return findings
    for pattern, suggestion in _BLAME_PATTERNS:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            findings.append({
                "phrase": match.group(0),
                "suggestion": suggestion,
            })
    return findings


def _classify_category(text: str) -> tuple[str, dict[str, int]]:
    lower = text.lower()
    scores: dict[str, int] = {}
    for category, keywords in _ROOT_CAUSE_PATTERNS.items():
        hits = sum(1 for kw in keywords if kw in lower)
        if hits:
            scores[category] = hits
    if not scores:
        return "process", {}
    best = max(scores.items(), key=lambda item: (item[1], item[0]))[0]
    return best, scores


def parse_timeline(text: str, reference_date: str | None = None) -> dict[str, Any]:
    """Parse raw timeline lines into sorted UTC events and detected milestones."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    events: list[dict[str, Any]] = []
    unparsed: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = _ISO_LINE_RE.match(line) or _TIME_ONLY_RE.match(line)
        if not match:
            unparsed.append(line)
            continue
        ts_raw, tag, message = match.group(1), match.group(2), match.group(3).strip()
        dt = _parse_ts(ts_raw, reference_date=reference_date)
        stage = _infer_stage(tag, message)
        events.append({
            "timestamp": _format_ts(dt),
            "stage": stage,
            "message": message,
        })

    events.sort(key=lambda item: item["timestamp"])
    milestones: dict[str, str] = {}
    for ev in events:
        stage = ev["stage"]
        if stage in ("started", "detected", "acknowledged", "mitigated"):
            milestones.setdefault(stage, ev["timestamp"])
        elif stage == "resolved":
            milestones["resolved"] = ev["timestamp"]

    return {
        "events": events,
        "event_count": len(events),
        "milestones": milestones,
        "unparsed_lines": unparsed,
    }


def _diff_minutes(start_iso: str | None, end_iso: str | None) -> float | None:
    if not start_iso or not end_iso:
        return None
    delta = (_parse_ts(end_iso) - _parse_ts(start_iso)).total_seconds() / 60.0
    if delta < 0:
        return None
    return round(delta, 2)


def compute_metrics(
    events: list[dict[str, Any]] | None = None,
    milestones: dict[str, str] | None = None,
    severity: str = "SEV2",
    sla_minutes: float | None = None,
) -> dict[str, Any]:
    """Compute MTTD, MTTA, TTM, MTTR, and SLA compliance."""
    sev = severity.upper().strip()
    if sev not in _SEVERITY_TARGETS:
        raise ValueError("severity must be one of SEV0, SEV1, SEV2, SEV3")

    derived: dict[str, str] = {}
    if events:
        for ev in sorted(events, key=lambda x: str(x.get("timestamp", ""))):
            stage = str(ev.get("stage", "")).lower()
            ts = ev.get("timestamp")
            if not ts:
                continue
            if stage in ("started", "detected", "acknowledged", "mitigated"):
                derived.setdefault(stage, str(ts))
            elif stage == "resolved":
                derived["resolved"] = str(ts)
    if milestones:
        for key, val in milestones.items():
            if val:
                derived[str(key).lower()] = str(val)

    started = derived.get("started")
    detected = derived.get("detected")
    acknowledged = derived.get("acknowledged")
    mitigated = derived.get("mitigated")
    resolved = derived.get("resolved")

    mttd = _diff_minutes(started, detected)
    mtta = _diff_minutes(detected or started, acknowledged)
    ttm = _diff_minutes(started or detected, mitigated)
    mttr = _diff_minutes(detected or started, resolved)
    total_duration = _diff_minutes(started or detected, resolved or mitigated)

    targets = _SEVERITY_TARGETS[sev]
    target_checks = {
        "mttd_within_target": None if mttd is None else mttd <= targets["mttd_min"],
        "mtta_within_target": None if mtta is None else mtta <= targets["mtta_min"],
        "mttr_within_target": None if mttr is None else mttr <= targets["mttr_min"],
    }
    sla_limit = float(sla_minutes) if sla_minutes is not None else targets["mttr_min"]
    sla_breached = total_duration > sla_limit if total_duration is not None else None

    warnings: list[str] = []
    for req in ("started", "detected", "resolved"):
        if req not in derived:
            warnings.append(f"Missing milestone: {req}")

    return {
        "severity": sev,
        "milestones": derived,
        "mttd_minutes": mttd,
        "mtta_minutes": mtta,
        "ttm_minutes": ttm,
        "mttr_minutes": mttr,
        "total_duration_minutes": total_duration,
        "targets": targets,
        "target_checks": target_checks,
        "sla_limit_minutes": sla_limit,
        "sla_breached": sla_breached,
        "warnings": warnings,
    }


def scaffold_five_whys(
    summary: str,
    symptoms: str = "",
    whys: list[str] | None = None,
    contributing_factors: list[str] | None = None,
) -> dict[str, Any]:
    """Classify root-cause category, check blameless tone, and build 5-Whys scaffold."""
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("summary must be a non-empty string")
    combined = f"{summary}\n{symptoms}\n" + "\n".join(whys or [])
    category, scores = _classify_category(combined)
    prompts = _WHY_PROMPTS[category]

    chain: list[dict[str, Any]] = []
    provided = [str(w).strip() for w in (whys or []) if str(w).strip()]
    for idx in range(5):
        answer = provided[idx] if idx < len(provided) else ""
        chain.append({
            "step": idx + 1,
            "prompt": prompts[idx],
            "answer": answer or "TBD: document systemic evidence here",
            "completed": bool(answer),
        })

    blame_hits = _scan_blame(combined + "\n" + "\n".join(contributing_factors or []))
    return {
        "root_cause_category": category,
        "category_scores": scores,
        "five_whys": chain,
        "completed_steps": sum(1 for item in chain if item["completed"]),
        "contributing_factors": [str(f).strip() for f in (contributing_factors or []) if str(f).strip()],
        "blameless": len(blame_hits) == 0,
        "blame_findings": blame_hits,
    }


def _parse_action_line(raw: str) -> dict[str, str]:
    match = _MD_TASK_RE.match(raw)
    body = match.group(2) if match else raw.strip()
    owner_match = _OWNER_RE.search(body)
    prio_match = _PRIORITY_RE.search(body)
    date_match = _DATE_TOKEN_RE.search(body)
    lower = body.lower()
    action_type = "process"
    for cand in _VALID_ACTION_TYPES:
        if f"[{cand}]" in lower or f"({cand})" in lower or lower.startswith(f"{cand}:"):
            action_type = cand
            break
    title = _OWNER_RE.sub("", body)
    title = _PRIORITY_RE.sub("", title)
    title = _DATE_TOKEN_RE.sub("", title)
    title = re.sub(r"\[(prevent|detect|mitigate|process)\]", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s+", " ", title).strip(" -|:,")
    return {
        "title": title,
        "owner": f"@{owner_match.group(1)}" if owner_match else "",
        "priority": prio_match.group(1).upper() if prio_match else "",
        "due_date": date_match.group(1) if date_match else "",
        "type": action_type,
        "status": "done" if (match and match.group(1).lower() == "x") else "open",
    }


def validate_action_items(
    items: list[Any],
    severity: str = "SEV2",
    reference_date: str | None = None,
) -> dict[str, Any]:
    """Validate action items for owners, priorities, due dates, and completeness."""
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    sev = severity.upper().strip()
    if sev not in _SEVERITY_TARGETS:
        raise ValueError("severity must be one of SEV0, SEV1, SEV2, SEV3")

    ref_dt: date | None = None
    if reference_date:
        if not _ISO_DATE_RE.match(reference_date):
            raise ValueError("reference_date must be YYYY-MM-DD")
        ref_dt = date.fromisoformat(reference_date)

    normalized: list[dict[str, Any]] = []
    valid_count = 0
    overdue_count = 0
    for idx, entry in enumerate(items, start=1):
        if isinstance(entry, str):
            item = _parse_action_line(entry)
        elif isinstance(entry, dict):
            raw_prio = str(entry.get("priority", "")).strip()
            prio = _PRIORITY_ALIASES.get(raw_prio.lower(), raw_prio.upper())
            item = {
                "title": str(entry.get("title", "")).strip(),
                "owner": str(entry.get("owner", "")).strip(),
                "priority": prio,
                "due_date": str(entry.get("due_date", "")).strip(),
                "type": str(entry.get("type", "process")).strip().lower(),
                "status": str(entry.get("status", "open")).strip().lower(),
            }
        else:
            raise ValueError(f"Action item #{idx} must be a dict or string")

        issues: list[str] = []
        if len(item["title"]) < 5:
            issues.append("missing_or_vague_title")
        if not item["owner"]:
            issues.append("missing_owner")
        if item["priority"] not in _VALID_PRIORITIES:
            issues.append("invalid_or_missing_priority")
        if not _ISO_DATE_RE.match(item["due_date"]):
            issues.append("invalid_or_missing_due_date")
        else:
            try:
                due_dt = date.fromisoformat(item["due_date"])
                if ref_dt and item["status"] != "done" and due_dt < ref_dt:
                    issues.append("overdue")
                    overdue_count += 1
            except ValueError:
                issues.append("invalid_or_missing_due_date")
        if item["type"] not in _VALID_ACTION_TYPES:
            issues.append("invalid_type")

        item["index"] = idx
        item["valid"] = len(issues) == 0
        item["issues"] = issues
        if item["valid"]:
            valid_count += 1
        normalized.append(item)

    global_issues: list[str] = []
    if not normalized:
        global_issues.append("no_action_items")
    elif sev in ("SEV0", "SEV1"):
        has_prevent_or_detect = any(it["type"] in ("prevent", "detect") for it in normalized)
        if not has_prevent_or_detect:
            global_issues.append("high_severity_needs_prevent_or_detect_item")

    if not normalized:
        score = 0
    else:
        raw_score = round((valid_count / len(normalized)) * 100)
        score = max(0, raw_score - (15 if global_issues else 0))

    return {
        "total": len(normalized),
        "valid_count": valid_count,
        "overdue_count": overdue_count,
        "score": score,
        "global_issues": global_issues,
        "items": normalized,
    }


def _grade(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    return "D"


def render_postmortem(
    incident: dict[str, Any],
    timeline_text: str = "",
    events: list[dict[str, Any]] | None = None,
    whys: list[str] | None = None,
    contributing_factors: list[str] | None = None,
    action_items: list[Any] | None = None,
    went_well: list[str] | None = None,
    lessons_learned: list[str] | None = None,
    reference_date: str | None = None,
) -> dict[str, Any]:
    """Score postmortem completeness and render clean blameless Markdown."""
    if not isinstance(incident, dict):
        raise ValueError("incident must be an object")
    inc_id = str(incident.get("id", "INC-000")).strip() or "INC-000"
    title = str(incident.get("title", "Untitled Incident")).strip()
    severity = str(incident.get("severity", "SEV2")).upper().strip()
    inc_date = str(incident.get("date", "TBD")).strip()
    author = str(incident.get("author", "TBD")).strip()
    services = incident.get("services", [])
    if isinstance(services, str):
        services = [s.strip() for s in services.split(",") if s.strip()]
    impact = str(incident.get("impact", "")).strip()
    summary = str(incident.get("summary", title)).strip()

    parsed_timeline = parse_timeline(timeline_text) if timeline_text else {"events": events or [], "milestones": {}}
    final_events = parsed_timeline["events"] if timeline_text else (events or [])
    metrics = compute_metrics(events=final_events, milestones=incident.get("milestones"), severity=severity)
    rca = scaffold_five_whys(
        summary=summary,
        symptoms=impact,
        whys=whys,
        contributing_factors=contributing_factors,
    )
    actions = validate_action_items(action_items or [], severity=severity, reference_date=reference_date)
    well_list = [str(w).strip() for w in (went_well or []) if str(w).strip()]
    lesson_list = [str(item).strip() for item in (lessons_learned or []) if str(item).strip()]

    score = 0
    missing: list[str] = []
    if incident.get("title") and incident.get("author") and services:
        score += 15
    else:
        missing.append("metadata")
    if impact:
        score += 10
    else:
        missing.append("impact")
    if len(final_events) >= 3:
        score += 15
    else:
        missing.append("timeline")
    if metrics["mttd_minutes"] is not None and metrics["mttr_minutes"] is not None:
        score += 15
    else:
        missing.append("metrics_mttd_mttr")
    if rca["completed_steps"] >= 3:
        score += 15
    else:
        missing.append("five_whys")
    if rca["blameless"]:
        score += 10
    else:
        missing.append("blameless_language")
    if actions["total"] > 0 and actions["valid_count"] == actions["total"] and not actions["global_issues"]:
        score += 10
    else:
        missing.append("valid_action_items")
    if well_list or lesson_list:
        score += 10
    else:
        missing.append("lessons_and_went_well")

    lines: list[str] = [
        f"# Postmortem: {inc_id} — {title}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Severity | `{severity}` |",
        f"| Date | {inc_date} |",
        f"| Author | {author} |",
        f"| Services | {', '.join(services) if services else 'TBD'} |",
        f"| Root Cause Category | `{rca['root_cause_category']}` |",
        f"| Completeness Score | **{score}/100 (Grade {_grade(score)})** |",
        "",
        "## Executive Summary",
        summary,
        "",
        "## Customer & System Impact",
        impact or "TBD: quantify affected users, error rate, and SLA impact.",
        "",
        "## Response Metrics",
        "| Metric | Value (minutes) | Target (minutes) |",
        "| --- | --- | --- |",
        f"| MTTD | {metrics['mttd_minutes'] if metrics['mttd_minutes'] is not None else 'N/A'} | <= {metrics['targets']['mttd_min']} |",
        f"| MTTA | {metrics['mtta_minutes'] if metrics['mtta_minutes'] is not None else 'N/A'} | <= {metrics['targets']['mtta_min']} |",
        f"| TTM | {metrics['ttm_minutes'] if metrics['ttm_minutes'] is not None else 'N/A'} | — |",
        f"| MTTR | {metrics['mttr_minutes'] if metrics['mttr_minutes'] is not None else 'N/A'} | <= {metrics['targets']['mttr_min']} |",
        "",
        "## Timeline (UTC)",
        "| Timestamp | Stage | Event |",
        "| --- | --- | --- |",
    ]
    if final_events:
        for ev in final_events:
            lines.append(f"| `{ev.get('timestamp', '')}` | `{ev.get('stage', 'update')}` | {ev.get('message', '')} |")
    else:
        lines.append("| TBD | — | Add UTC incident timeline entries |")

    lines.extend(["", "## Root Cause Analysis (5-Whys)"])
    for step in rca["five_whys"]:
        lines.append(f"{step['step']}. **{step['prompt']}** — {step['answer']}")

    if rca["contributing_factors"]:
        lines.extend(["", "### Contributing Factors"])
        for factor in rca["contributing_factors"]:
            lines.append(f"- {factor}")

    lines.extend([
        "",
        "## Action Items",
        "| # | Type | Priority | Owner | Due Date | Action | Valid |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    if actions["items"]:
        for item in actions["items"]:
            flag = "yes" if item["valid"] else f"no ({', '.join(item['issues'])})"
            lines.append(
                f"| {item['index']} | `{item['type']}` | `{item['priority'] or 'TBD'}` | "
                f"{item['owner'] or 'TBD'} | {item['due_date'] or 'TBD'} | {item['title']} | {flag} |"
            )
    else:
        lines.append("| — | — | — | — | — | Add concrete follow-up action items | no |")

    lines.extend(["", "## What Went Well"])
    if well_list:
        lines.extend(f"- {entry}" for entry in well_list)
    else:
        lines.append("- TBD")

    lines.extend(["", "## Lessons Learned"])
    if lesson_list:
        lines.extend(f"- {entry}" for entry in lesson_list)
    else:
        lines.append("- TBD")

    if not rca["blameless"]:
        lines.extend(["", "## Blameless Review Notes"])
        for hit in rca["blame_findings"]:
            lines.append(f"- Found `{hit['phrase']}`: {hit['suggestion']}")

    return {
        "markdown": "\n".join(lines) + "\n",
        "completeness_score": score,
        "grade": _grade(score),
        "missing_sections": missing,
        "metrics": metrics,
        "root_cause": rca,
        "action_audit": actions,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "parse_timeline":
            result = parse_timeline(payload["text"], payload.get("reference_date"))
        elif name == "compute_metrics":
            result = compute_metrics(
                events=payload.get("events"),
                milestones=payload.get("milestones"),
                severity=str(payload.get("severity", "SEV2")),
                sla_minutes=payload.get("sla_minutes"),
            )
        elif name == "scaffold_five_whys":
            result = scaffold_five_whys(
                summary=payload["summary"],
                symptoms=str(payload.get("symptoms", "")),
                whys=payload.get("whys"),
                contributing_factors=payload.get("contributing_factors"),
            )
        elif name == "validate_action_items":
            result = validate_action_items(
                items=payload["items"],
                severity=str(payload.get("severity", "SEV2")),
                reference_date=payload.get("reference_date"),
            )
        elif name == "render_postmortem":
            result = render_postmortem(
                incident=payload["incident"],
                timeline_text=str(payload.get("timeline_text", "")),
                events=payload.get("events"),
                whys=payload.get("whys"),
                contributing_factors=payload.get("contributing_factors"),
                action_items=payload.get("action_items"),
                went_well=payload.get("went_well"),
                lessons_learned=payload.get("lessons_learned"),
                reference_date=payload.get("reference_date"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Blameless SRE incident postmortem toolkit")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
