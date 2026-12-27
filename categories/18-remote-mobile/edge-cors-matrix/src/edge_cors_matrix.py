"""Multi-origin CORS policy auditor and browser preflight simulator (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-edge-cors-matrix"

_UNSAFE_METHODS = frozenset({"TRACE", "CONNECT"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cors_policy",
        "description": "Audit a CORS policy for wildcard/credential traps, null/HTTP origins, and unsafe methods.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "max_allowed_age_s": {"type": "integer"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "simulate_preflight",
        "description": "Simulate a browser OPTIONS preflight check against a declarative CORS policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "origin": {"type": "string"},
                "method": {"type": "string"},
                "request_headers": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["policy", "origin", "method"],
        },
    },
    {
        "name": "build_cors_matrix",
        "description": "Evaluate an origins x methods preflight compatibility matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "origins": {"type": "array", "items": {"type": "string"}},
                "methods": {"type": "array", "items": {"type": "string"}},
                "request_headers": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["policy", "origins", "methods"],
        },
    },
    {
        "name": "render_cors_report_md",
        "description": "Render a Markdown CORS compliance audit and preflight matrix report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "origins": {"type": "array", "items": {"type": "string"}},
                "methods": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["policy"],
        },
    },
]


def _normalize_policy(policy: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    origins = [str(o).strip() for o in (policy.get("allowed_origins") or []) if str(o).strip()]
    methods = [str(m).strip().upper() for m in (policy.get("allowed_methods") or ["GET"]) if str(m).strip()]
    headers = [str(h).strip() for h in (policy.get("allowed_headers") or []) if str(h).strip()]
    expose = [str(h).strip() for h in (policy.get("expose_headers") or []) if str(h).strip()]
    return {
        "allowed_origins": origins,
        "allowed_methods": methods,
        "allowed_headers": headers,
        "expose_headers": expose,
        "allow_credentials": bool(policy.get("allow_credentials", False)),
        "max_age_s": int(policy.get("max_age_s", 600)),
    }


def _origin_matches(origin: str, pattern: str) -> bool:
    orig = origin.strip().lower()
    pat = pattern.strip().lower()
    if pat == "*":
        return True
    if orig == pat:
        return True
    if "://*." in pat and "://" in orig:
        ps, ph = pat.split("://", 1)
        os_, oh = orig.split("://", 1)
        if ps == os_ and ph.startswith("*."):
            suffix = ph[1:]
            if oh.endswith(suffix):
                sub = oh[: -len(suffix)]
                return bool(sub) and "." not in sub
    return False


def audit_cors_policy(policy: dict[str, Any], max_allowed_age_s: int = 86400) -> dict[str, Any]:
    """Audit a CORS policy for security and spec-compliance issues."""
    if max_allowed_age_s < 0:
        raise ValueError("max_allowed_age_s must be >= 0")
    pol = _normalize_policy(policy)
    findings: list[dict[str, str]] = []

    if not pol["allowed_origins"]:
        findings.append({"code": "CRS-001", "severity": "warning", "message": "allowed_origins is empty; all cross-origin calls will be denied."})

    has_star_origin = "*" in pol["allowed_origins"]
    if has_star_origin and pol["allow_credentials"]:
        findings.append({"code": "CRS-002", "severity": "critical", "message": "Wildcard origin '*' cannot be combined with allow_credentials=true."})
    elif has_star_origin:
        findings.append({"code": "CRS-003", "severity": "warning", "message": "Wildcard origin '*' allows any external site."})

    for orig in pol["allowed_origins"]:
        low = orig.lower()
        if low == "null":
            findings.append({"code": "CRS-004", "severity": "critical", "message": "Origin 'null' is unsafe and easily spoofed via sandboxed iframes."})
        elif low.startswith("http://") and not low.startswith("http://localhost"):
            findings.append({"code": "CRS-005", "severity": "high", "message": f"Non-HTTPS origin '{orig}' risks downgrade/MITM exposure."})

    if pol["allow_credentials"] and "*" in pol["allowed_headers"]:
        findings.append({"code": "CRS-006", "severity": "high", "message": "Wildcard allowed_headers '*' is ignored/unsafe when allow_credentials=true."})
    if pol["allow_credentials"] and "*" in pol["expose_headers"]:
        findings.append({"code": "CRS-007", "severity": "warning", "message": "Wildcard expose_headers '*' does not apply when allow_credentials=true."})

    bad_methods = [m for m in pol["allowed_methods"] if m in _UNSAFE_METHODS]
    if bad_methods:
        findings.append({"code": "CRS-008", "severity": "high", "message": f"Unsafe HTTP method(s) allowed: {', '.join(bad_methods)}."})

    if pol["max_age_s"] < 0 or pol["max_age_s"] > max_allowed_age_s:
        findings.append({"code": "CRS-009", "severity": "warning", "message": f"max_age_s {pol['max_age_s']} exceeds {max_allowed_age_s}s ceiling."})

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    score = max(0, 100 - crit * 30 - high * 15 - warn * 5)

    return {
        "plugin_id": PLUGIN_ID,
        "status": status,
        "score": score,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def simulate_preflight(
    policy: dict[str, Any],
    origin: str,
    method: str,
    request_headers: list[str] | None = None,
) -> dict[str, Any]:
    """Simulate a browser OPTIONS preflight check and return emitted response headers."""
    pol = _normalize_policy(policy)
    orig = str(origin or "").strip()
    meth = str(method or "").strip().upper()
    req_hdrs = [str(h).strip() for h in (request_headers or []) if str(h).strip()]
    if not orig or not meth:
        raise ValueError("origin and method must be non-empty strings")

    origin_ok = any(_origin_matches(orig, pat) for pat in pol["allowed_origins"])
    method_ok = meth in pol["allowed_methods"] or "*" in pol["allowed_methods"]
    allowed_hdr_low = {h.lower() for h in pol["allowed_headers"]}
    disallowed_hdrs = [
        h for h in req_hdrs
        if "*" not in allowed_hdr_low and h.lower() not in allowed_hdr_low
    ]
    headers_ok = len(disallowed_hdrs) == 0
    invalid_star_creds = "*" in pol["allowed_origins"] and pol["allow_credentials"]
    allowed = origin_ok and method_ok and headers_ok and not invalid_star_creds

    reason = "ok"
    if invalid_star_creds:
        reason = "wildcard_with_credentials_invalid"
    elif not origin_ok:
        reason = "origin_not_allowed"
    elif not method_ok:
        reason = "method_not_allowed"
    elif not headers_ok:
        reason = f"header_not_allowed:{','.join(disallowed_hdrs)}"

    resp_headers: dict[str, str] = {}
    if allowed:
        echo_origin = "*" if ("*" in pol["allowed_origins"] and not pol["allow_credentials"]) else orig
        resp_headers["Access-Control-Allow-Origin"] = echo_origin
        resp_headers["Access-Control-Allow-Methods"] = ", ".join(pol["allowed_methods"])
        if req_hdrs:
            resp_headers["Access-Control-Allow-Headers"] = ", ".join(pol["allowed_headers"] or req_hdrs)
        if pol["allow_credentials"]:
            resp_headers["Access-Control-Allow-Credentials"] = "true"
        if pol["max_age_s"] > 0:
            resp_headers["Access-Control-Max-Age"] = str(pol["max_age_s"])
        if echo_origin != "*":
            resp_headers["Vary"] = "Origin"

    return {
        "plugin_id": PLUGIN_ID,
        "origin": orig,
        "method": meth,
        "allowed": allowed,
        "reason": reason,
        "response_headers": resp_headers,
    }


def build_cors_matrix(
    policy: dict[str, Any],
    origins: list[str],
    methods: list[str],
    request_headers: list[str] | None = None,
) -> dict[str, Any]:
    """Build an origin x method preflight matrix for a CORS policy."""
    if not isinstance(origins, list) or not isinstance(methods, list):
        raise ValueError("origins and methods must be lists")
    rows: list[dict[str, Any]] = []
    allowed_count = 0
    total_count = 0
    for orig in origins:
        cells: dict[str, str] = {}
        for meth in methods:
            res = simulate_preflight(policy, orig, meth, request_headers=request_headers)
            total_count += 1
            if res["allowed"]:
                allowed_count += 1
                cells[str(meth).upper()] = "allow"
            else:
                cells[str(meth).upper()] = f"deny({res['reason']})"
        rows.append({"origin": orig, "methods": cells})

    return {
        "plugin_id": PLUGIN_ID,
        "total_checks": total_count,
        "allowed_count": allowed_count,
        "denied_count": total_count - allowed_count,
        "matrix": rows,
    }


def render_cors_report_md(
    policy: dict[str, Any],
    origins: list[str] | None = None,
    methods: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a Markdown CORS compliance audit and preflight matrix report."""
    audit = audit_cors_policy(policy)
    pol = _normalize_policy(policy)
    test_origins = origins or pol["allowed_origins"] or ["https://other.example.test"]
    test_methods = [m.upper() for m in (methods or ["GET", "POST", "DELETE"])]
    matrix = build_cors_matrix(policy, test_origins, test_methods)

    lines = [
        "# Edge CORS Policy Audit Report",
        f"- **Status**: `{audit['status']}` (score: `{audit['score']}/100`)",
        f"- **Preflight checks**: `{matrix['allowed_count']}` allow / `{matrix['denied_count']}` deny",
        "",
        "| Origin | " + " | ".join(test_methods) + " |",
        "| --- | " + " | ".join("---" for _ in test_methods) + " |",
    ]
    for row in matrix["matrix"]:
        vals = " | ".join(row["methods"][m] for m in test_methods)
        lines.append(f"| {row['origin']} | {vals} |")

    return {
        "plugin_id": PLUGIN_ID,
        "status": audit["status"],
        "score": audit["score"],
        "markdown_report": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for edge-cors-matrix."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_cors_policy":
        return audit_cors_policy(**args)
    if name == "simulate_preflight":
        return simulate_preflight(**args)
    if name == "build_cors_matrix":
        return build_cors_matrix(**args)
    if name == "render_cors_report_md":
        return render_cors_report_md(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Multi-origin CORS preflight and header auditor.")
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
