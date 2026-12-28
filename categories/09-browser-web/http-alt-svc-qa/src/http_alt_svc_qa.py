"""Offline HTTP Alt-Svc, HSTS, and TLS-upgrade header parser and auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-http-alt-svc-qa"

_PRELOAD_MIN_MAX_AGE = 31_536_000  # 1 year
_RECOMMENDED_MAX_AGE = 63_072_000  # 2 years
_MODERN_ALPN = {"h3", "h3-29", "h2", "h2c", "http/1.1"}
_LEGACY_DRAFT_ALPN = {"h3-29", "h3-27", "h3-28", "h3-q050"}
_ALT_ENTRY_RE = re.compile(r'^\s*([A-Za-z0-9_.%-]+)\s*=\s*"([^"]*)"\s*(.*)$')
_ALT_PARAM_RE = re.compile(r";\s*([a-zA-Z0-9_-]+)\s*=\s*([0-9]+|\"[^\"]*\")")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_hsts_header",
        "description": "Parse a Strict-Transport-Security (HSTS) header into max-age, flags, and syntax warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {"hsts": {"type": "string"}},
            "required": ["hsts"],
        },
    },
    {
        "name": "audit_hsts_preload",
        "description": "Evaluate HSTS preload eligibility (max-age >= 31536000, includeSubDomains, preload).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hsts": {"type": "string"},
                "is_https": {"type": "boolean"},
            },
            "required": ["hsts"],
        },
    },
    {
        "name": "parse_alt_svc_header",
        "description": "Parse RFC 7838 Alt-Svc header entries into ALPN protocol, authority host/port, ma, and persist.",
        "inputSchema": {
            "type": "object",
            "properties": {"alt_svc": {"type": "string"}},
            "required": ["alt_svc"],
        },
    },
    {
        "name": "audit_alt_svc_header",
        "description": "Audit Alt-Svc entries for deprecated draft HTTP/3 ALPNs, invalid ports, and extreme ma lifetimes.",
        "inputSchema": {
            "type": "object",
            "properties": {"alt_svc": {"type": "string"}},
            "required": ["alt_svc"],
        },
    },
    {
        "name": "transport_headers_summary",
        "description": "Combine HSTS, Alt-Svc, and Upgrade-Insecure-Requests audits into a single score and report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hsts": {"type": "string"},
                "alt_svc": {"type": "string"},
                "expect_ct": {"type": "string"},
                "csp_upgrade_insecure": {"type": "boolean"},
            },
        },
    },
]


def _parse_hsts(header: str) -> dict[str, Any]:
    max_age: int | None = None
    include_subdomains = False
    preload = False
    seen: set[str] = set()
    warnings: list[str] = []
    errors: list[str] = []

    for raw in header.split(";"):
        tok = raw.strip()
        if not tok:
            continue
        if "=" in tok:
            k, v = tok.split("=", 1)
            key = k.strip().lower()
            val = v.strip().strip('"')
        else:
            key = tok.lower()
            val = None

        if key in seen:
            warnings.append(f"Duplicate HSTS directive '{key}'.")
        seen.add(key)

        if key == "max-age":
            if val is None or not re.fullmatch(r"\d+", val):
                errors.append(f"Invalid max-age value: {val}")
            else:
                max_age = int(val)
        elif key == "includesubdomains":
            if val is not None:
                warnings.append("includeSubDomains should not take a value.")
            include_subdomains = True
        elif key == "preload":
            if val is not None:
                warnings.append("preload should not take a value.")
            preload = True
        else:
            warnings.append(f"Unknown HSTS directive '{key}'.")

    if max_age is None:
        errors.append("Missing required max-age directive.")

    return {
        "max_age": max_age,
        "max_age_days": round(max_age / 86400.0, 2) if max_age is not None else None,
        "include_subdomains": include_subdomains,
        "preload": preload,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


def _parse_hsts_header(args: dict[str, Any]) -> dict[str, Any]:
    hsts = args.get("hsts")
    if not isinstance(hsts, str):
        raise ValueError("hsts must be a string")
    return _parse_hsts(hsts)


def _audit_hsts_preload(args: dict[str, Any]) -> dict[str, Any]:
    hsts = args.get("hsts")
    if not isinstance(hsts, str):
        raise ValueError("hsts must be a string")
    is_https = bool(args.get("is_https", True))
    parsed = _parse_hsts(hsts)
    findings: list[dict[str, Any]] = []
    penalty = 0

    if not is_https:
        findings.append({"code": "hsts_over_plain_http", "severity": "high", "message": "Browsers ignore HSTS headers received over plain HTTP."})
        penalty += 30
    for err in parsed["errors"]:
        findings.append({"code": "invalid_hsts_syntax", "severity": "high", "message": err})
        penalty += 25
    if parsed["max_age"] is not None:
        if parsed["max_age"] == 0:
            findings.append({"code": "hsts_disabled", "severity": "high", "message": "max-age=0 disables HSTS enforcement."})
            penalty += 35
        elif parsed["max_age"] < _PRELOAD_MIN_MAX_AGE:
            findings.append({"code": "hsts_max_age_below_preload", "severity": "medium", "message": f"max-age={parsed['max_age']} is below preload requirement ({_PRELOAD_MIN_MAX_AGE})."})
            penalty += 15
        elif parsed["max_age"] < _RECOMMENDED_MAX_AGE:
            findings.append({"code": "hsts_max_age_below_recommended", "severity": "info", "message": "Consider max-age=63072000 (2 years) for best practice."})
    if not parsed["include_subdomains"]:
        findings.append({"code": "missing_include_subdomains", "severity": "medium", "message": "includeSubDomains is required for HSTS preload."})
        penalty += 15
    if not parsed["preload"]:
        findings.append({"code": "missing_preload_directive", "severity": "low", "message": "preload directive is absent; header will not qualify for preload lists."})
        penalty += 8

    preload_eligible = (
        is_https
        and parsed["valid"]
        and (parsed["max_age"] or 0) >= _PRELOAD_MIN_MAX_AGE
        and parsed["include_subdomains"]
        and parsed["preload"]
    )
    return {
        "preload_eligible": preload_eligible,
        "parsed": parsed,
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _parse_alt_svc(header: str) -> dict[str, Any]:
    raw = header.strip()
    if raw.lower() == "clear":
        return {"is_clear": True, "entries": [], "errors": []}

    entries: list[dict[str, Any]] = []
    errors: list[str] = []
    for part in raw.split(","):
        item = part.strip()
        if not item:
            continue
        match = _ALT_ENTRY_RE.match(item)
        if not match:
            errors.append(f"Malformed Alt-Svc member: {item}")
            continue
        proto = match.group(1).lower()
        authority = match.group(2).strip()
        rest = match.group(3)
        host = ""
        port: int | None = None
        if authority.startswith("["):
            end_br = authority.find("]")
            if end_br > 0 and end_br + 1 < len(authority) and authority[end_br + 1] == ":":
                host = authority[: end_br + 1]
                p_str = authority[end_br + 2 :]
                port = int(p_str) if p_str.isdigit() else None
        elif ":" in authority:
            host, p_str = authority.rsplit(":", 1)
            port = int(p_str) if p_str.isdigit() else None
        else:
            errors.append(f"Alt-Svc authority missing port: {authority}")

        ma = 86400
        persist = 0
        for pm in _ALT_PARAM_RE.finditer(rest):
            pkey = pm.group(1).lower()
            pval = pm.group(2).strip('"')
            if pkey == "ma" and pval.isdigit():
                ma = int(pval)
            elif pkey == "persist" and pval.isdigit():
                persist = int(pval)

        entries.append(
            {
                "protocol": proto,
                "host": host or None,
                "port": port,
                "ma": ma,
                "persist": persist,
                "is_http3": proto == "h3" or proto.startswith("h3-"),
            }
        )
    return {"is_clear": False, "entries": entries, "errors": errors}


def _parse_alt_svc_header(args: dict[str, Any]) -> dict[str, Any]:
    alt_svc = args.get("alt_svc")
    if not isinstance(alt_svc, str):
        raise ValueError("alt_svc must be a string")
    return _parse_alt_svc(alt_svc)


def _audit_alt_svc_header(args: dict[str, Any]) -> dict[str, Any]:
    alt_svc = args.get("alt_svc")
    if not isinstance(alt_svc, str):
        raise ValueError("alt_svc must be a string")
    parsed = _parse_alt_svc(alt_svc)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for err in parsed["errors"]:
        findings.append({"code": "invalid_alt_svc_syntax", "severity": "high", "message": err})
        penalty += 20

    for entry in parsed["entries"]:
        proto = entry["protocol"]
        port = entry["port"]
        if proto in _LEGACY_DRAFT_ALPN:
            findings.append({"code": "deprecated_http3_draft_alpn", "severity": "medium", "protocol": proto, "message": f"Draft HTTP/3 ALPN '{proto}' is deprecated; advertise 'h3'."})
            penalty += 12
        elif proto == "h2c":
            findings.append({"code": "cleartext_alt_svc", "severity": "high", "protocol": proto, "message": "Alt-Svc advertises cleartext HTTP/2 (h2c)."})
            penalty += 25
        elif proto not in _MODERN_ALPN:
            findings.append({"code": "unrecognized_alpn", "severity": "low", "protocol": proto, "message": f"Unrecognized ALPN protocol '{proto}'."})
            penalty += 5
        if port is None or port < 1 or port > 65535:
            findings.append({"code": "invalid_alt_svc_port", "severity": "high", "protocol": proto, "port": port, "message": f"Invalid port in Alt-Svc entry: {port}."})
            penalty += 18
        if entry["ma"] > 2_592_000:
            findings.append({"code": "excessive_alt_svc_ma", "severity": "low", "protocol": proto, "ma": entry["ma"], "message": f"Alt-Svc ma={entry['ma']}s exceeds 30 days; verify rollback agility."})
            penalty += 5
        elif entry["ma"] == 0:
            findings.append({"code": "zero_alt_svc_ma", "severity": "info", "protocol": proto, "message": "ma=0 immediately invalidates cached alternative service."})

    return {
        "parsed": parsed,
        "has_http3": any(e["protocol"] == "h3" for e in parsed["entries"]),
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _transport_headers_summary(args: dict[str, Any]) -> dict[str, Any]:
    hsts = args.get("hsts")
    alt_svc = args.get("alt_svc")
    expect_ct = args.get("expect_ct")
    hsts_res = _audit_hsts_preload({"hsts": hsts}) if isinstance(hsts, str) else None
    alt_res = _audit_alt_svc_header({"alt_svc": alt_svc}) if isinstance(alt_svc, str) else None

    warnings: list[str] = []
    if isinstance(expect_ct, str) and expect_ct.strip():
        warnings.append("Expect-CT is deprecated and ignored by modern browsers; rely on HSTS and CT policies.")
    if args.get("csp_upgrade_insecure") is False:
        warnings.append("Consider enabling CSP upgrade-insecure-requests to migrate legacy subresources.")

    scores = [r["score"] for r in (hsts_res, alt_res) if r is not None]
    overall = round(sum(scores) / len(scores)) if scores else 100
    if warnings and expect_ct:
        overall = max(0, overall - 5)

    return {
        "overall_score": overall,
        "hsts_audit": hsts_res,
        "alt_svc_audit": alt_res,
        "warnings": warnings,
    }


_HANDLERS = {
    "parse_hsts_header": _parse_hsts_header,
    "audit_hsts_preload": _audit_hsts_preload,
    "parse_alt_svc_header": _parse_alt_svc_header,
    "audit_alt_svc_header": _audit_alt_svc_header,
    "transport_headers_summary": _transport_headers_summary,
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
    parser = argparse.ArgumentParser(description="Offline HTTP Alt-Svc and HSTS header auditor.")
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
