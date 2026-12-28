"""Offline HTTP Reporting-Endpoints, Report-To, and NEL header parser and sampling simulator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-http-csp-report"

_EP_ENTRY_RE = re.compile(r'^\s*([a-zA-Z0-9_.*-]+)\s*=\s*"([^"]+)"\s*$')

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_reporting_endpoints",
        "description": "Parse HTTP Reporting-Endpoints structured-field dictionary header.",
        "inputSchema": {
            "type": "object",
            "properties": {"header": {"type": "string"}},
            "required": ["header"],
        },
    },
    {
        "name": "parse_report_to",
        "description": "Parse legacy JSON Report-To header groups and emit deprecation/validation notices.",
        "inputSchema": {
            "type": "object",
            "properties": {"header": {"type": "string"}},
            "required": ["header"],
        },
    },
    {
        "name": "audit_nel_policy",
        "description": "Validate a Network Error Logging (NEL) JSON header and verify its report_to target.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nel": {"type": "string"},
                "reporting_endpoints": {"type": "string"},
                "report_to": {"type": "string"},
            },
            "required": ["nel"],
        },
    },
    {
        "name": "simulate_report_sampling",
        "description": "Estimate expected NEL/Reporting-API event counts and KB/day from traffic and fractions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requests_per_day": {"type": "integer"},
                "error_rate": {"type": "number"},
                "success_fraction": {"type": "number"},
                "failure_fraction": {"type": "number"},
                "avg_report_bytes": {"type": "integer"},
            },
            "required": ["requests_per_day", "error_rate"],
        },
    },
    {
        "name": "reporting_audit_summary",
        "description": "Run combined Reporting-Endpoints, Report-To, and NEL header audits into a single report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reporting_endpoints": {"type": "string"},
                "report_to": {"type": "string"},
                "nel": {"type": "string"},
            },
        },
    },
]


def _parse_endpoints(header: str) -> dict[str, Any]:
    endpoints: dict[str, str] = {}
    errors: list[str] = []
    warnings: list[str] = []
    for part in header.split(","):
        raw = part.strip()
        if not raw:
            continue
        m = _EP_ENTRY_RE.match(raw)
        if not m:
            errors.append(f"Invalid Reporting-Endpoints entry: {raw}")
            continue
        name, url = m.group(1), m.group(2).strip()
        if name in endpoints:
            warnings.append(f"Duplicate endpoint name '{name}'.")
        if not url.lower().startswith("https://"):
            errors.append(f"Endpoint '{name}' must use https:// scheme (got '{url}').")
        endpoints[name] = url
    return {
        "endpoint_count": len(endpoints),
        "endpoints": endpoints,
        "errors": errors,
        "warnings": warnings,
        "valid": len(errors) == 0 and len(endpoints) > 0,
    }


def _parse_legacy_report_to(header: str) -> dict[str, Any]:
    raw = header.strip()
    if not raw:
        return {"group_count": 0, "groups": [], "errors": ["Report-To header is empty."], "warnings": []}
    wrapped = raw if raw.startswith("[") else f"[{raw}]"
    try:
        parsed = json.loads(wrapped)
    except json.JSONDecodeError as exc:
        return {"group_count": 0, "groups": [], "errors": [f"Invalid Report-To JSON: {exc}"], "warnings": []}

    if not isinstance(parsed, list):
        return {"group_count": 0, "groups": [], "errors": ["Report-To must decode to a list of objects."], "warnings": []}

    groups: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = ["Report-To is legacy; migrate to Reporting-Endpoints for modern browsers."]
    for idx, grp in enumerate(parsed, start=1):
        if not isinstance(grp, dict):
            errors.append(f"Group #{idx} must be a JSON object.")
            continue
        name = str(grp.get("group", "default"))
        max_age = grp.get("max_age")
        eps = grp.get("endpoints")
        if not isinstance(max_age, int) or max_age <= 0:
            errors.append(f"Group '{name}' requires positive integer max_age.")
        if not isinstance(eps, list) or not eps:
            errors.append(f"Group '{name}' requires non-empty endpoints list.")
        else:
            for ep in eps:
                url = str(ep.get("url", "")) if isinstance(ep, dict) else ""
                if not url.lower().startswith("https://"):
                    errors.append(f"Group '{name}' endpoint must use https:// (got '{url}').")
        groups.append({"group": name, "max_age": max_age, "endpoints": eps})

    return {
        "group_count": len(groups),
        "groups": groups,
        "errors": errors,
        "warnings": warnings,
        "valid": len(errors) == 0 and len(groups) > 0,
    }


def _parse_reporting_endpoints(args: dict[str, Any]) -> dict[str, Any]:
    header = args.get("header")
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    return _parse_endpoints(header)


def _parse_report_to(args: dict[str, Any]) -> dict[str, Any]:
    header = args.get("header")
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    return _parse_legacy_report_to(header)


def _audit_nel_policy(args: dict[str, Any]) -> dict[str, Any]:
    nel_raw = args.get("nel")
    if not isinstance(nel_raw, str):
        raise ValueError("nel must be a string")
    findings: list[dict[str, Any]] = []
    penalty = 0
    try:
        nel = json.loads(nel_raw)
    except json.JSONDecodeError as exc:
        return {"valid": False, "score": 0, "findings": [{"code": "invalid_nel_json", "severity": "high", "message": f"Invalid NEL JSON: {exc}"}]}
    if not isinstance(nel, dict):
        return {"valid": False, "score": 0, "findings": [{"code": "invalid_nel_type", "severity": "high", "message": "NEL header must be a JSON object."}]}

    known_names: set[str] = set()
    if isinstance(args.get("reporting_endpoints"), str):
        known_names.update(_parse_endpoints(args["reporting_endpoints"])["endpoints"].keys())
    if isinstance(args.get("report_to"), str):
        for g in _parse_legacy_report_to(args["report_to"])["groups"]:
            known_names.add(g["group"])

    max_age = nel.get("max_age")
    if not isinstance(max_age, int) or max_age < 0:
        findings.append({"code": "missing_or_invalid_max_age", "severity": "high", "message": "NEL requires non-negative integer max_age."})
        penalty += 25

    report_to_name = nel.get("report_to")
    if not isinstance(report_to_name, str) or not report_to_name.strip():
        findings.append({"code": "missing_report_to", "severity": "high", "message": "NEL policy is missing report_to group name."})
        penalty += 25
    elif known_names and report_to_name not in known_names:
        findings.append({"code": "dangling_report_to_ref", "severity": "high", "group": report_to_name, "message": f"NEL report_to='{report_to_name}' does not match any declared endpoint group."})
        penalty += 20

    for key in ("success_fraction", "failure_fraction"):
        if key in nel:
            val = nel[key]
            if not isinstance(val, (int, float)) or val < 0.0 or val > 1.0:
                findings.append({"code": "invalid_fraction", "severity": "high", "field": key, "message": f"{key} must be between 0.0 and 1.0."})
                penalty += 20

    succ_frac = float(nel.get("success_fraction", 0.0)) if isinstance(nel.get("success_fraction"), (int, float)) else 0.0
    if succ_frac > 0.1:
        findings.append({"code": "high_success_fraction", "severity": "medium", "value": succ_frac, "message": f"success_fraction={succ_frac} can generate heavy telemetry volume; keep <= 0.05."})
        penalty += 12

    return {
        "valid": not any(f["severity"] == "high" for f in findings),
        "policy": nel,
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _simulate_report_sampling(args: dict[str, Any]) -> dict[str, Any]:
    reqs = args.get("requests_per_day")
    err_rate = args.get("error_rate")
    if not isinstance(reqs, int) or reqs < 0:
        raise ValueError("requests_per_day must be a non-negative integer")
    if not isinstance(err_rate, (int, float)) or err_rate < 0 or err_rate > 1:
        raise ValueError("error_rate must be between 0 and 1")
    succ_frac = float(args.get("success_fraction", 0.0))
    fail_frac = float(args.get("failure_fraction", 1.0))
    avg_bytes = int(args.get("avg_report_bytes", 512))
    if not (0 <= succ_frac <= 1) or not (0 <= fail_frac <= 1):
        raise ValueError("sampling fractions must be between 0 and 1")
    if avg_bytes <= 0:
        raise ValueError("avg_report_bytes must be positive")

    failed_reqs = reqs * float(err_rate)
    ok_reqs = reqs - failed_reqs
    sampled_failures = failed_reqs * fail_frac
    sampled_successes = ok_reqs * succ_frac
    total_reports = sampled_failures + sampled_successes
    daily_kb = round((total_reports * avg_bytes) / 1024.0, 2)
    return {
        "requests_per_day": reqs,
        "expected_failure_reports": round(sampled_failures, 2),
        "expected_success_reports": round(sampled_successes, 2),
        "expected_total_reports": round(total_reports, 2),
        "estimated_daily_kb": daily_kb,
        "estimated_daily_mb": round(daily_kb / 1024.0, 3),
    }


def _reporting_audit_summary(args: dict[str, Any]) -> dict[str, Any]:
    ep_res = _parse_endpoints(args["reporting_endpoints"]) if isinstance(args.get("reporting_endpoints"), str) else None
    rt_res = _parse_legacy_report_to(args["report_to"]) if isinstance(args.get("report_to"), str) else None
    nel_res = _audit_nel_policy(args) if isinstance(args.get("nel"), str) else None

    penalty = 0
    if ep_res is not None and not ep_res["valid"]:
        penalty += 30
    if rt_res is not None:
        penalty += 10  # legacy header notice
        if not rt_res["valid"]:
            penalty += 25
    if nel_res is not None:
        penalty += max(0, 100 - nel_res["score"]) // 2

    return {
        "overall_score": max(0, 100 - penalty),
        "reporting_endpoints": ep_res,
        "report_to": rt_res,
        "nel_audit": nel_res,
    }


_HANDLERS = {
    "parse_reporting_endpoints": _parse_reporting_endpoints,
    "parse_report_to": _parse_report_to,
    "audit_nel_policy": _audit_nel_policy,
    "simulate_report_sampling": _simulate_report_sampling,
    "reporting_audit_summary": _reporting_audit_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline HTTP Reporting-API and NEL auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
