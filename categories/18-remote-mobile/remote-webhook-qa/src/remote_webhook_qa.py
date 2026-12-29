"""Declarative webhook endpoint hygiene, timeout, and subscription auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-remote-webhook-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_webhook_endpoints",
        "description": "Audit webhook configs for HTTPS, TLS floor, signature checks, idempotency, and timeouts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
                "max_timeout_ms": {"type": "integer"},
                "min_timeout_ms": {"type": "integer"},
                "max_retries": {"type": "integer"},
                "min_tls_version": {"type": "string"},
            },
            "required": ["endpoints"],
        },
    },
    {
        "name": "build_timeout_matrix",
        "description": "Compute worst-case delivery duration across retries and exponential backoff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
                "backoff_base_ms": {"type": "integer"},
                "backoff_cap_ms": {"type": "integer"},
                "delivery_sla_ms": {"type": "integer"},
            },
            "required": ["endpoints"],
        },
    },
    {
        "name": "check_event_subscriptions",
        "description": "Check required event coverage, wildcard subscriptions, and duplicate fan-out.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
                "catalog_events": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["endpoints"],
        },
    },
    {
        "name": "render_webhook_report",
        "description": "Generate a Markdown webhook compliance and timeout matrix report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
                "catalog_events": {"type": "array", "items": {"type": "string"}},
                "delivery_sla_ms": {"type": "integer"},
            },
            "required": ["endpoints"],
        },
    },
]


def _parse_url_parts(raw_url: str) -> tuple[str, str, str]:
    text = raw_url.strip()
    if "://" not in text:
        return "", "", text
    scheme, rest = text.split("://", 1)
    authority = rest.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    path = "/" + rest.split("/", 1)[1] if "/" in rest else "/"
    host = authority.rsplit("@", 1)[-1]
    if host.startswith("[") and "]" in host:
        host = host[: host.index("]") + 1]
    elif ":" in host:
        host = host.split(":", 1)[0]
    return scheme.lower(), host.lower(), path


def _tls_numeric(ver: str) -> float:
    cleaned = str(ver or "").strip().lower().replace("tlsv", "").replace("tls", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def audit_webhook_endpoints(
    endpoints: list[dict[str, Any]],
    max_timeout_ms: int = 10000,
    min_timeout_ms: int = 1000,
    max_retries: int = 6,
    min_tls_version: str = "1.2",
) -> dict[str, Any]:
    """Validate webhook endpoint security, timeout bounds, signing, and idempotency."""
    if not isinstance(endpoints, list):
        raise ValueError("endpoints must be a list")
    if min_timeout_ms < 1 or max_timeout_ms < min_timeout_ms or max_retries < 0:
        raise ValueError("Invalid timeout or retry threshold parameters")

    min_tls = _tls_numeric(min_tls_version)
    findings: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    for idx, ep in enumerate(endpoints):
        if not isinstance(ep, dict):
            raise ValueError(f"endpoints[{idx}] must be an object")
        eid = str(ep.get("id") or f"endpoint-{idx + 1}").strip()
        if eid in seen_ids:
            findings.append({"endpoint_id": eid, "code": "WHK-000", "severity": "high", "message": "Duplicate endpoint id."})
        seen_ids.add(eid)

        url = str(ep.get("url") or "").strip()
        scheme, host, _ = _parse_url_parts(url)
        if not scheme or not host:
            findings.append({"endpoint_id": eid, "code": "WHK-001", "severity": "critical", "message": "Invalid endpoint URL."})
        elif scheme != "https":
            findings.append({"endpoint_id": eid, "code": "WHK-002", "severity": "critical", "message": f"Non-HTTPS scheme '{scheme}' disallowed."})

        if "@" in url.split("/", 3)[2] if url.count("/") >= 2 else False:
            findings.append({"endpoint_id": eid, "code": "WHK-003", "severity": "critical", "message": "Embedded credentials in URL authority."})

        timeout_ms = int(ep.get("timeout_ms", 0))
        if timeout_ms < min_timeout_ms:
            findings.append({"endpoint_id": eid, "code": "WHK-004", "severity": "warning", "message": f"timeout_ms {timeout_ms} below floor {min_timeout_ms}."})
        elif timeout_ms > max_timeout_ms:
            findings.append({"endpoint_id": eid, "code": "WHK-005", "severity": "high", "message": f"timeout_ms {timeout_ms} exceeds cap {max_timeout_ms}."})

        if not bool(ep.get("verify_signature", False)):
            findings.append({"endpoint_id": eid, "code": "WHK-006", "severity": "critical", "message": "HMAC signature verification disabled."})
        elif not str(ep.get("signature_header") or "X-Signature-256").strip():
            findings.append({"endpoint_id": eid, "code": "WHK-007", "severity": "warning", "message": "Missing signature_header name."})

        idem_hdr = str(ep.get("idempotency_header") or "").strip()
        if not idem_hdr:
            findings.append({"endpoint_id": eid, "code": "WHK-008", "severity": "high", "message": "Missing idempotency_header for replay-safe delivery."})

        retries = int(ep.get("retry_max", 3))
        if retries < 0 or retries > max_retries:
            findings.append({"endpoint_id": eid, "code": "WHK-009", "severity": "warning", "message": f"retry_max {retries} outside 0..{max_retries}."})

        tls_ver = _tls_numeric(str(ep.get("tls_min_version") or "1.2"))
        if tls_ver < min_tls:
            findings.append({"endpoint_id": eid, "code": "WHK-010", "severity": "high", "message": f"TLS floor {tls_ver or 'unset'} < required {min_tls}."})

        events = ep.get("events") or []
        if isinstance(events, list) and any(str(ev).strip() == "*" for ev in events):
            findings.append({"endpoint_id": eid, "code": "WHK-011", "severity": "warning", "message": "Wildcard '*' event subscription increases fan-out noise."})

    counts = {"critical": 0, "high": 0, "warning": 0}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1
    score = max(0, 100 - counts["critical"] * 25 - counts["high"] * 12 - counts["warning"] * 5)
    status = "fail" if counts["critical"] > 0 else ("warn" if counts["high"] > 0 or counts["warning"] > 0 else "pass")

    return {
        "plugin_id": PLUGIN_ID,
        "endpoint_count": len(endpoints),
        "status": status,
        "score": score,
        "severity_counts": counts,
        "findings": findings,
    }


def build_timeout_matrix(
    endpoints: list[dict[str, Any]],
    backoff_base_ms: int = 1000,
    backoff_cap_ms: int = 30000,
    delivery_sla_ms: int = 60000,
) -> dict[str, Any]:
    """Calculate worst-case total delivery elapsed time including backoff delays."""
    if not isinstance(endpoints, list):
        raise ValueError("endpoints must be a list")
    if backoff_base_ms < 0 or backoff_cap_ms < backoff_base_ms or delivery_sla_ms <= 0:
        raise ValueError("Invalid backoff or SLA parameters")

    rows: list[dict[str, Any]] = []
    breaches: list[str] = []
    for idx, ep in enumerate(endpoints):
        eid = str(ep.get("id") or f"endpoint-{idx + 1}")
        timeout_ms = max(0, int(ep.get("timeout_ms", 3000)))
        retries = max(0, int(ep.get("retry_max", 3)))
        attempts = retries + 1
        active_ms = attempts * timeout_ms
        backoff_ms = 0
        for attempt_idx in range(retries):
            backoff_ms += min(backoff_cap_ms, backoff_base_ms * (2 ** attempt_idx))
        total_ms = active_ms + backoff_ms
        exceeds = total_ms > delivery_sla_ms
        if exceeds:
            breaches.append(eid)
        rows.append({
            "endpoint_id": eid,
            "attempts": attempts,
            "timeout_ms": timeout_ms,
            "active_wait_ms": active_ms,
            "backoff_wait_ms": backoff_ms,
            "worst_case_total_ms": total_ms,
            "exceeds_sla": exceeds,
        })

    return {
        "plugin_id": PLUGIN_ID,
        "delivery_sla_ms": delivery_sla_ms,
        "sla_breach_count": len(breaches),
        "sla_breaches": breaches,
        "matrix": rows,
    }


def check_event_subscriptions(
    endpoints: list[dict[str, Any]],
    catalog_events: list[str] | None = None,
) -> dict[str, Any]:
    """Audit event subscription coverage, duplicates, and wildcard fan-out."""
    if not isinstance(endpoints, list):
        raise ValueError("endpoints must be a list")
    subscribers: dict[str, list[str]] = {}
    wildcard_eps: list[str] = []
    for idx, ep in enumerate(endpoints):
        eid = str(ep.get("id") or f"endpoint-{idx + 1}")
        events = ep.get("events") or []
        if not isinstance(events, list):
            raise ValueError(f"endpoints[{idx}].events must be a list")
        for ev in events:
            name = str(ev).strip()
            if name == "*":
                wildcard_eps.append(eid)
            if name:
                subscribers.setdefault(name, []).append(eid)

    catalog = [str(e).strip() for e in (catalog_events or []) if str(e).strip()]
    uncovered = [ev for ev in catalog if ev not in subscribers and not wildcard_eps]
    multi_subscribed = {ev: sorted(set(eps)) for ev, eps in sorted(subscribers.items()) if len(set(eps)) > 1}
    unknown = [ev for ev in sorted(subscribers.keys()) if catalog and ev != "*" and ev not in catalog]

    return {
        "plugin_id": PLUGIN_ID,
        "distinct_events": len(subscribers),
        "wildcard_endpoints": sorted(set(wildcard_eps)),
        "uncovered_catalog_events": uncovered,
        "unknown_subscribed_events": unknown,
        "multi_subscribed_events": multi_subscribed,
    }


def render_webhook_report(
    endpoints: list[dict[str, Any]],
    catalog_events: list[str] | None = None,
    delivery_sla_ms: int = 60000,
) -> dict[str, Any]:
    """Generate a combined Markdown audit and timeout matrix report."""
    audit = audit_webhook_endpoints(endpoints)
    matrix = build_timeout_matrix(endpoints, delivery_sla_ms=delivery_sla_ms)
    subs = check_event_subscriptions(endpoints, catalog_events=catalog_events)

    lines = [
        "# Webhook Endpoint Hygiene Report",
        f"- **Status**: `{audit['status']}` (score: `{audit['score']}/100`)",
        f"- **SLA breaches**: `{matrix['sla_breach_count']}` (cap: `{delivery_sla_ms} ms`)",
        f"- **Uncovered events**: `{len(subs['uncovered_catalog_events'])}`",
        "",
        "| Endpoint | Attempts | Timeout (ms) | Backoff (ms) | Worst-Case (ms) | SLA |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in matrix["matrix"]:
        lines.append(
            f"| {row['endpoint_id']} | {row['attempts']} | {row['timeout_ms']} | "
            f"{row['backoff_wait_ms']} | {row['worst_case_total_ms']} | "
            f"{'BREACH' if row['exceeds_sla'] else 'ok'} |"
        )
    return {
        "plugin_id": PLUGIN_ID,
        "status": audit["status"],
        "score": audit["score"],
        "markdown_report": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for remote-webhook-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_webhook_endpoints":
        return audit_webhook_endpoints(**args)
    if name == "build_timeout_matrix":
        return build_timeout_matrix(**args)
    if name == "check_event_subscriptions":
        return check_event_subscriptions(**args)
    if name == "render_webhook_report":
        return render_webhook_report(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Webhook endpoint hygiene and timeout matrix auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
