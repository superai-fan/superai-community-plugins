"""Webhook Dead-Letter Failure Clusterer (superai-webhook-dlq-triage).

Pure Python 3.12 standard-library module clustering dead-letter webhook failures
by endpoint host, HTTP status, and normalized error signature to separate
transient outages from permanent poison payloads.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-dlq-triage"

REMEDIATION_MAP: dict[str, str] = {
    "transient_retryable": "hold and replay in rate-capped batches once endpoint recovers",
    "rate_limited": "slow outbound concurrency and honor Retry-After backoff header",
    "auth_failure": "pause endpoint and verify signing secret or token rotation",
    "poison_payload": "quarantine records and validate payload against receiver schema",
    "endpoint_missing": "disable stale subscription and notify subscriber owner",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_failure_kind",
        "description": "Classify an HTTP status code and error body into a failure category and retryability flag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status_code": {"type": "integer"},
                "error_body": {"type": "string", "default": ""},
            },
            "required": ["status_code"],
        },
    },
    {
        "name": "cluster_dlq_failures",
        "description": "Cluster dead-letter webhook records by endpoint host, status code, and normalized error signature.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["records"],
        },
    },
    {
        "name": "rank_failing_endpoints",
        "description": "Aggregate failure counts, poison ratios, and retryable shares per endpoint host.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["records"],
        },
    },
    {
        "name": "build_triage_report",
        "description": "Render a prioritized Markdown DLQ triage report with root-cause clusters and remediation steps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Webhook DLQ Triage Report"},
            },
            "required": ["records"],
        },
    },
]


def _extract_host(url: str) -> str:
    text = str(url or "").strip().lower()
    if "://" in text:
        text = text.split("://", 1)[1]
    host = text.split("/", 1)[0].split("?", 1)[0].strip()
    return host or "unknown.example.test"


def _normalize_signature(error_body: str) -> str:
    text = str(error_body or "").strip().lower()
    if not text:
        return "empty_body"
    text = re.sub(r"\b[0-9a-f]{8,}\b", "<hex>", text)
    text = re.sub(r"\b\d+\b", "<n>", text)
    text = re.sub(r"\s+", " ", text)
    return text[:96]


def classify_failure_kind(
    status_code: int,
    error_body: str = "",
) -> dict[str, Any]:
    """Classify HTTP status and error body into a failure category."""
    code = int(status_code)
    low = str(error_body or "").lower()

    if code == 429 or "rate limit" in low or "too many" in low:
        kind = "rate_limited"
        retryable = True
    elif code in {401, 403} or "signature" in low or "unauthorized" in low:
        kind = "auth_failure"
        retryable = False
    elif code in {404, 410}:
        kind = "endpoint_missing"
        retryable = False
    elif code in {400, 415, 422} or "schema" in low or "invalid json" in low:
        kind = "poison_payload"
        retryable = False
    elif code >= 500 or code == 408 or code == 0 or "timeout" in low or "reset" in low:
        kind = "transient_retryable"
        retryable = True
    else:
        kind = "poison_payload" if 400 <= code < 500 else "transient_retryable"
        retryable = code >= 500

    return {
        "status_code": code,
        "failure_kind": kind,
        "retryable": retryable,
        "remediation": REMEDIATION_MAP[kind],
    }


def cluster_dlq_failures(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Cluster DLQ failure records by host, status code, and error fingerprint."""
    if not isinstance(records, list):
        raise ValueError("records must be a list")

    clusters: dict[tuple[str, int, str], dict[str, Any]] = {}
    transient_total = 0
    poison_total = 0

    for idx, raw in enumerate(records):
        if not isinstance(raw, dict):
            raise ValueError(f"records[{idx}] must be an object")
        host = _extract_host(str(raw.get("endpoint_url", raw.get("host", "unknown.example.test"))))
        code = int(raw.get("status_code", 503))
        err_body = str(raw.get("error_body", ""))
        sig = _normalize_signature(err_body)
        cls = classify_failure_kind(code, err_body)

        if cls["retryable"]:
            transient_total += 1
        else:
            poison_total += 1

        key = (host, code, sig)
        if key not in clusters:
            cid = hashlib.sha256(f"{host}|{code}|{sig}".encode("utf-8")).hexdigest()[:8].upper()
            clusters[key] = {
                "cluster_id": f"DLQ-{cid}",
                "host": host,
                "status_code": code,
                "failure_kind": cls["failure_kind"],
                "retryable": cls["retryable"],
                "signature": sig,
                "remediation": cls["remediation"],
                "count": 0,
                "sample_event_ids": [],
            }
        bucket = clusters[key]
        bucket["count"] += 1
        ev_id = str(raw.get("event_id", f"evt-{idx + 1}")).strip()
        if len(bucket["sample_event_ids"]) < 3 and ev_id not in bucket["sample_event_ids"]:
            bucket["sample_event_ids"].append(ev_id)

    ordered = sorted(clusters.values(), key=lambda c: (-c["count"], c["host"], c["status_code"]))
    return {
        "total_records": len(records),
        "cluster_count": len(ordered),
        "retryable_count": transient_total,
        "non_retryable_count": poison_total,
        "clusters": ordered,
    }


def rank_failing_endpoints(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank failing endpoint hosts by total volume and poison ratio."""
    clustered = cluster_dlq_failures(records)
    hosts: dict[str, dict[str, Any]] = {}
    for cl in clustered["clusters"]:
        row = hosts.setdefault(cl["host"], {"host": cl["host"], "total": 0, "retryable": 0, "non_retryable": 0, "clusters": 0})
        row["total"] += cl["count"]
        row["clusters"] += 1
        if cl["retryable"]:
            row["retryable"] += cl["count"]
        else:
            row["non_retryable"] += cl["count"]

    ranked = []
    for row in hosts.values():
        poison_pct = round(row["non_retryable"] / max(1, row["total"]) * 100.0, 1)
        ranked.append({**row, "non_retryable_pct": poison_pct})
    ranked.sort(key=lambda r: (-r["total"], r["host"]))
    return {"endpoint_count": len(ranked), "endpoints": ranked}


def build_triage_report(
    records: list[dict[str, Any]],
    title: str = "Webhook DLQ Triage Report",
) -> dict[str, Any]:
    """Generate a prioritized Markdown triage report from DLQ records."""
    clustered = cluster_dlq_failures(records)
    ranked = rank_failing_endpoints(records)

    lines = [
        f"# {title}",
        "",
        f"- **Total Failures**: {clustered['total_records']} | **Clusters**: {clustered['cluster_count']}",
        f"- **Retryable (Replayable)**: {clustered['retryable_count']} | **Non-Retryable (Quarantine)**: {clustered['non_retryable_count']}",
        "",
        "## Top Failing Clusters",
        "| Cluster | Host | Code | Kind | Count | Retryable | Remediation |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for c in clustered["clusters"]:
        lines.append(
            f"| {c['cluster_id']} | {c['host']} | {c['status_code']} | {c['failure_kind']} | "
            f"{c['count']} | {'YES' if c['retryable'] else 'NO'} | {c['remediation']} |"
        )

    return {
        "total_records": clustered["total_records"],
        "cluster_count": clustered["cluster_count"],
        "endpoint_count": ranked["endpoint_count"],
        "markdown_report": "\n".join(lines),
    }


TOOL_HANDLERS = {
    "classify_failure_kind": classify_failure_kind,
    "cluster_dlq_failures": cluster_dlq_failures,
    "rank_failing_endpoints": rank_failing_endpoints,
    "build_triage_report": build_triage_report,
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
    parser = argparse.ArgumentParser(description="Webhook Dead-Letter Failure Clusterer CLI")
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
