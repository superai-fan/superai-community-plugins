"""Offline OpenTelemetry, RED, and USE observability design-review toolkit."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-observability-kit"

_UNBOUNDED_LABEL_PATTERNS = (
    "user_id",
    "userid",
    "account_id",
    "session_id",
    "trace_id",
    "span_id",
    "req_id",
    "correlation_id",
    "order_id",
    "email",
    "ip",
    "client_ip",
    "raw_path",
    "raw_url",
    "full_url",
    "query_string",
    "uuid",
    "timestamp",
    "pod_ip",
)

_REQUIRED_LOG_FIELDS = ("timestamp", "level", "service", "trace_id", "span_id", "message")
_RECOMMENDED_LOG_FIELDS = ("env", "version", "event", "duration_ms", "error_code")
_RED_SIGNALS = ("rate", "errors", "duration")
_USE_SIGNALS = ("utilization", "saturation", "errors")
_RUNBOOK_URL_RE = re.compile(r"^https?://[^\s/]+(?:/[^\s]*)?$")
_METRIC_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_metric_cardinality",
        "description": "Estimate active time-series counts and flag unbounded metric labels.",
        "input_schema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "array", "items": {"type": "object"}},
                "series_budget": {"type": "integer"},
                "label_value_warn": {"type": "integer"},
            },
            "required": ["metrics"],
        },
    },
    {
        "name": "audit_signal_coverage",
        "description": "Validate RED/USE telemetry coverage and structured log correlation keys.",
        "input_schema": {
            "type": "object",
            "properties": {
                "services": {"type": "array", "items": {"type": "object"}},
                "resources": {"type": "array", "items": {"type": "object"}},
                "log_fields": {"type": "array", "items": {"type": "string"}},
                "log_format": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "evaluate_trace_sampling",
        "description": "Evaluate head/tail trace sampling policies against span ingestion budgets.",
        "input_schema": {
            "type": "object",
            "properties": {
                "daily_spans": {"type": "integer"},
                "head_sample_rate": {"type": "number"},
                "error_ratio": {"type": "number"},
                "slow_ratio": {"type": "number"},
                "tail_sampling": {"type": "boolean"},
                "capture_errors": {"type": "boolean"},
                "slow_trace_ms": {"type": "integer"},
                "span_budget": {"type": "integer"},
                "cost_per_million_spans": {"type": "number"},
            },
            "required": ["daily_spans"],
        },
    },
    {
        "name": "audit_alert_routing",
        "description": "Audit alert rules for severity routing, owners, dedup windows, and runbooks.",
        "input_schema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "require_runbook_for_warn": {"type": "boolean"},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "render_observability_report",
        "description": "Generate a Markdown observability design-review report and gate status.",
        "input_schema": {
            "type": "object",
            "properties": {
                "service_name": {"type": "string"},
                "metrics": {"type": "array", "items": {"type": "object"}},
                "series_budget": {"type": "integer"},
                "services": {"type": "array", "items": {"type": "object"}},
                "resources": {"type": "array", "items": {"type": "object"}},
                "log_fields": {"type": "array", "items": {"type": "string"}},
                "log_format": {"type": "string"},
                "sampling": {"type": "object"},
                "alerts": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["service_name"],
        },
    },
]


def _is_unbounded_label(label_name: str) -> bool:
    low = label_name.strip().lower()
    if low in _UNBOUNDED_LABEL_PATTERNS:
        return True
    return any(low.endswith(f"_{suffix}") for suffix in ("uuid", "email", "raw_url", "token"))


def _audit_metric_cardinality(args: dict[str, Any]) -> dict[str, Any]:
    metrics = args.get("metrics")
    if not isinstance(metrics, list) or not metrics:
        raise ValueError("metrics must be a non-empty list")
    series_budget = int(args.get("series_budget", 100000))
    label_value_warn = int(args.get("label_value_warn", 500))
    if series_budget <= 0 or label_value_warn <= 0:
        raise ValueError("series_budget and label_value_warn must be positive")

    total_series = 0
    metric_reports: list[dict[str, Any]] = []
    blockers: list[str] = []
    warnings: list[str] = []

    for item in metrics:
        if not isinstance(item, dict) or not item.get("name"):
            raise ValueError("each metric must be an object with a non-empty name")
        name = str(item["name"]).strip()
        mtype = str(item.get("type", "gauge")).strip().lower()
        labels = item.get("labels", [])
        if not isinstance(labels, list):
            raise ValueError(f"labels for metric '{name}' must be a list")

        name_issues: list[str] = []
        if not _METRIC_NAME_RE.match(name):
            name_issues.append("non_snake_case_name")
            warnings.append(f"Metric '{name}' should use lowercase snake_case.")

        cardinality = 1
        flagged_labels: list[dict[str, Any]] = []
        for lbl in labels:
            if not isinstance(lbl, dict) or not lbl.get("name"):
                raise ValueError(f"each label in '{name}' must specify name")
            lname = str(lbl["name"]).strip()
            distinct = int(lbl.get("distinct_values", 1))
            if distinct <= 0:
                raise ValueError(f"distinct_values for '{name}.{lname}' must be >= 1")
            cardinality *= distinct
            unbounded = _is_unbounded_label(lname)
            if unbounded:
                flagged_labels.append({"name": lname, "distinct_values": distinct, "reason": "unbounded_key"})
                blockers.append(f"Metric '{name}' uses unbounded label '{lname}'.")
            elif distinct >= label_value_warn:
                flagged_labels.append({"name": lname, "distinct_values": distinct, "reason": "high_cardinality"})
                warnings.append(f"Metric '{name}' label '{lname}' has {distinct} values (>= {label_value_warn}).")

        bucket_mult = 1
        if mtype == "histogram":
            buckets = int(item.get("buckets", 10))
            if buckets <= 0:
                raise ValueError(f"buckets for histogram '{name}' must be >= 1")
            # +Inf, _sum, and _count add 3 series per bucket set
            bucket_mult = buckets + 3
        elif mtype == "summary":
            quantiles = int(item.get("quantiles", 3))
            bucket_mult = max(1, quantiles) + 2

        est_series = cardinality * bucket_mult
        total_series += est_series
        risk = "high" if any(f["reason"] == "unbounded_key" for f in flagged_labels) or est_series > series_budget else (
            "medium" if flagged_labels or est_series > int(series_budget * 0.4) else "low"
        )
        metric_reports.append({
            "name": name,
            "type": mtype,
            "label_combinations": cardinality,
            "multiplier": bucket_mult,
            "estimated_series": est_series,
            "risk": risk,
            "flagged_labels": flagged_labels,
            "naming_issues": name_issues,
        })

    utilization_pct = round((total_series / series_budget) * 100.0, 2)
    if total_series > series_budget:
        blockers.append(f"Total estimated series ({total_series}) exceeds budget ({series_budget}).")
    elif utilization_pct >= 80.0:
        warnings.append(f"Series budget utilization is {utilization_pct}% (>= 80%).")

    metric_reports.sort(key=lambda r: r["estimated_series"], reverse=True)
    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_estimated_series": total_series,
        "series_budget": series_budget,
        "budget_utilization_pct": utilization_pct,
        "metrics": metric_reports,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_signal_coverage(args: dict[str, Any]) -> dict[str, Any]:
    services = args.get("services", [])
    resources = args.get("resources", [])
    log_fields = args.get("log_fields", [])
    log_format = str(args.get("log_format", "json")).strip().lower()
    if not isinstance(services, list) or not isinstance(resources, list) or not isinstance(log_fields, list):
        raise ValueError("services, resources, and log_fields must be lists")

    red_details: list[dict[str, Any]] = []
    use_details: list[dict[str, Any]] = []
    gaps: list[str] = []

    red_hits = 0
    red_total = 0
    for svc in services:
        if not isinstance(svc, dict) or not svc.get("name"):
            raise ValueError("each service must be an object with name")
        sname = str(svc["name"]).strip()
        present = {str(s).strip().lower() for s in svc.get("signals", [])}
        missing = [sig for sig in _RED_SIGNALS if sig not in present]
        red_hits += len(_RED_SIGNALS) - len(missing)
        red_total += len(_RED_SIGNALS)
        if missing:
            gaps.append(f"Service '{sname}' missing RED signals: {', '.join(missing)}.")
        red_details.append({"name": sname, "present": sorted(present & set(_RED_SIGNALS)), "missing": missing})

    use_hits = 0
    use_total = 0
    for res in resources:
        if not isinstance(res, dict) or not res.get("name"):
            raise ValueError("each resource must be an object with name")
        rname = str(res["name"]).strip()
        present = {str(s).strip().lower() for s in res.get("signals", [])}
        missing = [sig for sig in _USE_SIGNALS if sig not in present]
        use_hits += len(_USE_SIGNALS) - len(missing)
        use_total += len(_USE_SIGNALS)
        if missing:
            gaps.append(f"Resource '{rname}' missing USE signals: {', '.join(missing)}.")
        use_details.append({"name": rname, "present": sorted(present & set(_USE_SIGNALS)), "missing": missing})

    norm_fields = {str(f).strip().lower() for f in log_fields}
    missing_req_logs = [f for f in _REQUIRED_LOG_FIELDS if f not in norm_fields]
    missing_rec_logs = [f for f in _RECOMMENDED_LOG_FIELDS if f not in norm_fields]
    structured_ok = log_format in {"json", "otlp", "logfmt"}
    if not structured_ok:
        gaps.append(f"Log format '{log_format}' is unstructured; prefer json, otlp, or logfmt.")
    if missing_req_logs:
        gaps.append(f"Missing required log fields: {', '.join(missing_req_logs)}.")

    red_pct = round((red_hits / red_total) * 100.0, 1) if red_total else 100.0
    use_pct = round((use_hits / use_total) * 100.0, 1) if use_total else 100.0
    log_pct = round(((len(_REQUIRED_LOG_FIELDS) - len(missing_req_logs)) / len(_REQUIRED_LOG_FIELDS)) * 100.0, 1)
    overall = round((red_pct * 0.4) + (use_pct * 0.25) + (log_pct * 0.35), 1)
    status = "READY" if overall >= 95.0 and structured_ok and not missing_req_logs else (
        "CONDITIONAL" if overall >= 70.0 else "BLOCKED"
    )
    return {
        "status": status,
        "overall_score": overall,
        "red_coverage_pct": red_pct,
        "use_coverage_pct": use_pct,
        "log_compliance_pct": log_pct,
        "structured_format": structured_ok,
        "log_format": log_format,
        "missing_required_log_fields": missing_req_logs,
        "missing_recommended_log_fields": missing_rec_logs,
        "red_details": red_details,
        "use_details": use_details,
        "gaps": gaps,
    }


def _evaluate_trace_sampling(args: dict[str, Any]) -> dict[str, Any]:
    daily_spans = int(args.get("daily_spans", 0))
    if daily_spans <= 0:
        raise ValueError("daily_spans must be positive")
    head_rate = float(args.get("head_sample_rate", 0.1))
    error_ratio = float(args.get("error_ratio", 0.01))
    slow_ratio = float(args.get("slow_ratio", 0.02))
    tail_sampling = bool(args.get("tail_sampling", False))
    capture_errors = bool(args.get("capture_errors", True))
    slow_trace_ms = int(args.get("slow_trace_ms", 1000))
    span_budget = int(args.get("span_budget", max(daily_spans // 5, 100000)))
    cost_per_million = float(args.get("cost_per_million_spans", 1.5))

    if not (0.0 < head_rate <= 1.0):
        raise ValueError("head_sample_rate must be in (0, 1]")
    if not (0.0 <= error_ratio <= 1.0) or not (0.0 <= slow_ratio <= 1.0):
        raise ValueError("error_ratio and slow_ratio must be in [0, 1]")
    if span_budget <= 0 or slow_trace_ms <= 0 or cost_per_million < 0:
        raise ValueError("span_budget and slow_trace_ms must be positive and cost non-negative")

    head_spans = daily_spans * head_rate
    if tail_sampling:
        extra_errors = (daily_spans * error_ratio * (1.0 - head_rate)) if capture_errors else 0.0
        extra_slow = daily_spans * slow_ratio * (1.0 - head_rate)
        kept_spans = min(float(daily_spans), head_spans + extra_errors + extra_slow)
        error_capture_pct = 100.0 if capture_errors else round(head_rate * 100.0, 1)
    else:
        kept_spans = head_spans
        error_capture_pct = round(head_rate * 100.0, 1)

    kept_int = int(math.ceil(kept_spans))
    budget_pct = round((kept_int / span_budget) * 100.0, 2)
    monthly_cost = round((kept_int * 30.0 / 1_000_000.0) * cost_per_million, 2)

    recommendations: list[str] = []
    if not tail_sampling and head_rate < 0.25:
        recommendations.append("Enable tail sampling so errors and slow traces are retained without raising head rate.")
    if tail_sampling and not capture_errors:
        recommendations.append("Turn on capture_errors in tail sampling policy to preserve 100% of error traces.")
    if kept_int > span_budget:
        suggested = max(0.01, round((span_budget * 0.85) / daily_spans, 4))
        recommendations.append(f"Projected spans exceed budget; lower baseline head_sample_rate toward {suggested}.")
    if slow_trace_ms > 5000:
        recommendations.append("slow_trace_ms threshold > 5000ms may miss degraded tail latency; consider 1000-2000ms.")

    verdict = "READY"
    if kept_int > span_budget or (not tail_sampling and error_capture_pct < 20.0):
        verdict = "BLOCKED" if kept_int > int(span_budget * 1.2) else "CONDITIONAL"
    elif recommendations:
        verdict = "CONDITIONAL"

    return {
        "verdict": verdict,
        "daily_spans": daily_spans,
        "projected_kept_spans": kept_int,
        "span_budget": span_budget,
        "budget_utilization_pct": budget_pct,
        "effective_sample_rate_pct": round((kept_int / daily_spans) * 100.0, 2),
        "error_capture_pct": error_capture_pct,
        "tail_sampling": tail_sampling,
        "slow_trace_ms": slow_trace_ms,
        "estimated_monthly_cost": monthly_cost,
        "recommendations": recommendations,
    }


def _audit_alert_routing(args: dict[str, Any]) -> dict[str, Any]:
    alerts = args.get("alerts")
    if not isinstance(alerts, list) or not alerts:
        raise ValueError("alerts must be a non-empty list")
    require_runbook_warn = bool(args.get("require_runbook_for_warn", False))

    findings: list[dict[str, Any]] = []
    blockers = 0
    warnings = 0
    seen_names: set[str] = set()
    page_alerts = 0

    for item in alerts:
        if not isinstance(item, dict) or not item.get("name"):
            raise ValueError("each alert must be an object with a non-empty name")
        name = str(item["name"]).strip()
        severity = str(item.get("severity", "warning")).strip().lower()
        owner = str(item.get("owner", "")).strip()
        channel = str(item.get("channel", "")).strip()
        runbook = str(item.get("runbook_url", "")).strip()
        dedup_minutes = int(item.get("dedup_minutes", 0))
        eval_window = str(item.get("for_window", "")).strip()

        issues: list[dict[str, str]] = []
        if name.lower() in seen_names:
            issues.append({"level": "warning", "msg": "duplicate_alert_name"})
        seen_names.add(name.lower())

        is_page = severity in {"critical", "page", "sev1", "sev2", "p1", "p2"}
        if is_page:
            page_alerts += 1
        if not owner:
            issues.append({"level": "blocker" if is_page else "warning", "msg": "missing_owner"})
        if not channel:
            issues.append({"level": "blocker" if is_page else "warning", "msg": "missing_channel"})
        if is_page or require_runbook_warn:
            if not runbook:
                issues.append({"level": "blocker", "msg": "missing_runbook_url"})
            elif not _RUNBOOK_URL_RE.match(runbook):
                issues.append({"level": "blocker", "msg": "invalid_runbook_url"})
        elif runbook and not _RUNBOOK_URL_RE.match(runbook):
            issues.append({"level": "warning", "msg": "invalid_runbook_url"})

        if dedup_minutes < 5:
            issues.append({"level": "warning", "msg": "short_or_missing_dedup_window"})
        if is_page and not eval_window:
            issues.append({"level": "warning", "msg": "missing_for_window"})

        for iss in issues:
            if iss["level"] == "blocker":
                blockers += 1
            else:
                warnings += 1

        findings.append({
            "name": name,
            "severity": severity,
            "is_page": is_page,
            "owner": owner,
            "channel": channel,
            "runbook_valid": bool(runbook and _RUNBOOK_URL_RE.match(runbook)),
            "issues": issues,
        })

    status = "BLOCKED" if blockers > 0 else ("CONDITIONAL" if warnings > 0 else "READY")
    return {
        "status": status,
        "total_alerts": len(alerts),
        "page_alerts": page_alerts,
        "blocker_count": blockers,
        "warning_count": warnings,
        "alerts": findings,
    }


def _render_observability_report(args: dict[str, Any]) -> dict[str, Any]:
    service_name = str(args.get("service_name", "")).strip()
    if not service_name:
        raise ValueError("service_name is required")

    sections: list[str] = [f"# Observability Design Review: {service_name}", ""]
    statuses: list[str] = []

    if args.get("metrics"):
        mres = _audit_metric_cardinality({
            "metrics": args["metrics"],
            "series_budget": args.get("series_budget", 100000),
        })
        statuses.append(mres["status"])
        sections.extend([
            "## 1. Metric Cardinality",
            f"- Status: **{mres['status']}**",
            f"- Estimated Active Series: `{mres['total_estimated_series']}` / `{mres['series_budget']}` ({mres['budget_utilization_pct']}%)",
        ])
        for b in mres["blockers"]:
            sections.append(f"- Blocker: {b}")
        for w in mres["warnings"]:
            sections.append(f"- Warning: {w}")
        sections.append("")

    if args.get("services") or args.get("resources") or args.get("log_fields"):
        sres = _audit_signal_coverage({
            "services": args.get("services", []),
            "resources": args.get("resources", []),
            "log_fields": args.get("log_fields", []),
            "log_format": args.get("log_format", "json"),
        })
        statuses.append(sres["status"])
        sections.extend([
            "## 2. RED/USE & Structured Log Coverage",
            f"- Status: **{sres['status']}** (overall `{sres['overall_score']}`)",
            f"- RED: `{sres['red_coverage_pct']}%` | USE: `{sres['use_coverage_pct']}%` | Logs: `{sres['log_compliance_pct']}%` (`{sres['log_format']}`)",
        ])
        for gap in sres["gaps"]:
            sections.append(f"- Gap: {gap}")
        sections.append("")

    if isinstance(args.get("sampling"), dict) and args["sampling"].get("daily_spans"):
        tres = _evaluate_trace_sampling(args["sampling"])
        statuses.append(tres["verdict"])
        sections.extend([
            "## 3. Trace Sampling Policy",
            f"- Verdict: **{tres['verdict']}**",
            f"- Kept Spans/Day: `{tres['projected_kept_spans']}` / `{tres['span_budget']}` ({tres['budget_utilization_pct']}%)",
            f"- Error Capture: `{tres['error_capture_pct']}%` | Est. Monthly Cost: `${tres['estimated_monthly_cost']}`",
        ])
        for rec in tres["recommendations"]:
            sections.append(f"- Action: {rec}")
        sections.append("")

    if args.get("alerts"):
        ares = _audit_alert_routing({"alerts": args["alerts"]})
        statuses.append(ares["status"])
        sections.extend([
            "## 4. Alert Routing & Runbooks",
            f"- Status: **{ares['status']}** (`{ares['page_alerts']}` page / `{ares['total_alerts']}` total)",
            f"- Blockers: `{ares['blocker_count']}` | Warnings: `{ares['warning_count']}`",
            "",
        ])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "service_name": service_name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_metric_cardinality": _audit_metric_cardinality,
    "audit_signal_coverage": _audit_signal_coverage,
    "evaluate_trace_sampling": _evaluate_trace_sampling,
    "audit_alert_routing": _audit_alert_routing,
    "render_observability_report": _render_observability_report,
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
    parser = argparse.ArgumentParser(prog="observability-kit")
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
