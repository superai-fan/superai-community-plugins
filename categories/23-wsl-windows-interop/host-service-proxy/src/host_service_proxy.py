#!/usr/bin/env python3
"""Cross-Boundary Local API & CORS Config Linter (pure Python 3.12 stdlib).

Offline auditor for declarative local reverse-proxy routes and CORS policies
across WSL and host boundaries (localhost / example.test).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-host-service-proxy"

VALID_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"})
SAFE_SCHEMES = ("http://", "https://")
UPSTREAM_RE = re.compile(r"^(https?)://([A-Za-z0-9.-]+)(?:[:](\d+))?(/.*)?$")
ORIGIN_RE = re.compile(r"^(https?)://([A-Za-z0-9.-]+)(?:[:](\d+))?$")
MAX_SAFE_AGE = 86400

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cors_policy",
        "description": (
            "Audit a CORS policy object for wildcard origin with credentials, "
            "invalid origins, overly broad methods/headers, and max_age hygiene."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "audit_proxy_routes",
        "description": (
            "Audit local reverse-proxy route definitions for prefix validity, "
            "upstream URL syntax, port bounds, duplicates, and shadowed order."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["routes"],
        },
    },
    {
        "name": "simulate_cors_preflight",
        "description": (
            "Simulate an OPTIONS CORS preflight evaluation for origin, method, "
            "and header list against a declared CORS policy."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "origin": {"type": "string"},
                "method": {"type": "string"},
                "headers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                },
            },
            "required": ["policy", "origin", "method"],
        },
    },
    {
        "name": "render_proxy_manifest",
        "description": (
            "Compile validated proxy routes and CORS policy into a normalized "
            "declarative JSON gateway manifest."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "cors_policy": {
                    "type": "object",
                    "default": {},
                },
                "listen_host": {"type": "string", "default": "localhost"},
                "listen_port": {"type": "integer", "default": 8080},
            },
            "required": ["routes"],
        },
    },
]


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 20, "warning": 8, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_cors_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit a declarative CORS policy object."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")

    findings: list[dict[str, Any]] = []
    origins = [str(o).strip() for o in policy.get("allowed_origins", []) if str(o).strip()]
    methods = [str(m).strip().upper() for m in policy.get("allowed_methods", ["GET", "POST"]) if str(m).strip()]
    headers = [str(h).strip() for h in policy.get("allowed_headers", []) if str(h).strip()]
    allow_creds = bool(policy.get("allow_credentials", False))
    max_age = policy.get("max_age", 600)

    if not origins:
        findings.append({
            "code": "EMPTY_ALLOWED_ORIGINS",
            "severity": "warning",
            "message": "allowed_origins is empty; cross-origin browser calls will be blocked.",
        })

    has_wildcard_origin = "*" in origins
    if has_wildcard_origin and allow_creds:
        findings.append({
            "code": "WILDCARD_ORIGIN_WITH_CREDENTIALS",
            "severity": "error",
            "message": "Wildcard '*' origin cannot be safely paired with allow_credentials=true.",
        })
    elif has_wildcard_origin:
        findings.append({
            "code": "WILDCARD_ORIGIN",
            "severity": "warning",
            "message": "Prefer explicit localhost or example.test origins over '*'.",
        })

    for origin in origins:
        if origin == "*":
            continue
        m = ORIGIN_RE.match(origin)
        if not m:
            findings.append({
                "code": "INVALID_ORIGIN_FORMAT",
                "severity": "error",
                "message": f"Origin {origin!r} must be scheme://host[:port] without trailing slash.",
            })

    if "*" in methods:
        findings.append({
            "code": "WILDCARD_METHODS",
            "severity": "warning",
            "message": "Enumerate explicit HTTP methods instead of '*'.",
        })
    else:
        for method in methods:
            if method not in VALID_METHODS:
                findings.append({
                    "code": "INVALID_HTTP_METHOD",
                    "severity": "error",
                    "message": f"Unsupported HTTP method: {method!r}.",
                })

    if "*" in headers and allow_creds:
        findings.append({
            "code": "WILDCARD_HEADERS_WITH_CREDENTIALS",
            "severity": "error",
            "message": "Wildcard allowed_headers is disallowed when allow_credentials=true.",
        })

    if not isinstance(max_age, int) or isinstance(max_age, bool) or max_age < 0:
        findings.append({
            "code": "INVALID_MAX_AGE",
            "severity": "error",
            "message": f"max_age must be a non-negative integer, got {max_age!r}.",
        })
    elif max_age > MAX_SAFE_AGE:
        findings.append({
            "code": "EXCESSIVE_MAX_AGE",
            "severity": "warning",
            "message": f"max_age={max_age} exceeds 86400s; policy updates may lag across clients.",
        })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "valid": severity_counts["error"] == 0,
        "origin_count": len(origins),
        "method_count": len(methods),
        "allow_credentials": allow_creds,
        "severity_counts": severity_counts,
        "findings": findings,
        "security_score": _score(findings),
    }


def audit_proxy_routes(routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit reverse-proxy routes for duplicate prefixes, upstream syntax, and shadowing."""
    if not isinstance(routes, list):
        raise ValueError("routes must be a list of objects")

    findings: list[dict[str, Any]] = []
    seen_prefixes: dict[str, int] = {}
    prior_prefixes: list[tuple[int, str]] = []

    for idx, route in enumerate(routes):
        if not isinstance(route, dict):
            raise ValueError(f"Route at index {idx} must be an object")

        prefix = str(route.get("prefix", "")).strip()
        upstream = str(route.get("upstream", "")).strip()

        if not prefix or not prefix.startswith("/"):
            findings.append({
                "code": "INVALID_ROUTE_PREFIX",
                "severity": "error",
                "index": idx,
                "message": f"Route prefix {prefix!r} must start with '/'.",
            })
            continue

        norm_prefix = prefix.rstrip("/") or "/"
        if norm_prefix in seen_prefixes:
            findings.append({
                "code": "DUPLICATE_ROUTE_PREFIX",
                "severity": "error",
                "index": idx,
                "message": f"Duplicate route prefix {norm_prefix!r} (first at index {seen_prefixes[norm_prefix]}).",
            })
        else:
            for prev_idx, prev_prefix in prior_prefixes:
                if prev_prefix != "/" and norm_prefix.startswith(prev_prefix + "/"):
                    findings.append({
                        "code": "SHADOWED_ROUTE_PREFIX",
                        "severity": "warning",
                        "index": idx,
                        "message": (
                            f"Route {norm_prefix!r} appears after broader prefix "
                            f"{prev_prefix!r} (index {prev_idx}); place specific routes first."
                        ),
                    })
                    break
            seen_prefixes[norm_prefix] = idx
            prior_prefixes.append((idx, norm_prefix))

        m = UPSTREAM_RE.match(upstream)
        if not m:
            findings.append({
                "code": "INVALID_UPSTREAM_URL",
                "severity": "error",
                "index": idx,
                "message": f"Upstream {upstream!r} must match http(s)://host[:port][/path].",
            })
            continue

        port_str = m.group(3)
        if port_str is not None:
            port = int(port_str)
            if not (1 <= port <= 65535):
                findings.append({
                    "code": "INVALID_UPSTREAM_PORT",
                    "severity": "error",
                    "index": idx,
                    "message": f"Upstream port {port} is outside 1..65535.",
                })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "route_count": len(routes),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "health_score": _score(findings),
    }


def simulate_cors_preflight(
    policy: dict[str, Any],
    origin: str,
    method: str,
    headers: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate a simulated OPTIONS preflight check against a CORS policy."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")

    origins = [str(o).strip() for o in policy.get("allowed_origins", []) if str(o).strip()]
    methods = [str(m).strip().upper() for m in policy.get("allowed_methods", ["GET", "POST"]) if str(m).strip()]
    allowed_headers = [str(h).strip().lower() for h in policy.get("allowed_headers", []) if str(h).strip()]
    allow_creds = bool(policy.get("allow_credentials", False))

    req_origin = origin.strip()
    req_method = method.strip().upper()
    req_headers = [str(h).strip() for h in (headers or []) if str(h).strip()]

    reasons: list[str] = []
    origin_ok = req_origin in origins or ("*" in origins and not allow_creds)
    if not origin_ok:
        reasons.append(f"origin_denied:{req_origin}")

    method_ok = req_method in methods or "*" in methods
    if not method_ok:
        reasons.append(f"method_denied:{req_method}")

    denied_headers: list[str] = []
    for hdr in req_headers:
        h_low = hdr.lower()
        if h_low not in allowed_headers and not ("*" in allowed_headers and not allow_creds):
            denied_headers.append(hdr)
    if denied_headers:
        reasons.append(f"headers_denied:{','.join(denied_headers)}")

    allowed = origin_ok and method_ok and not denied_headers
    response_headers: dict[str, str] = {}
    if allowed:
        response_headers["Access-Control-Allow-Origin"] = req_origin if allow_creds else ("*" if "*" in origins else req_origin)
        response_headers["Access-Control-Allow-Methods"] = ", ".join(methods)
        if allowed_headers:
            response_headers["Access-Control-Allow-Headers"] = ", ".join(allowed_headers)
        if allow_creds:
            response_headers["Access-Control-Allow-Credentials"] = "true"
        response_headers["Access-Control-Max-Age"] = str(policy.get("max_age", 600))

    return {
        "allowed": allowed,
        "origin": req_origin,
        "method": req_method,
        "denied_headers": denied_headers,
        "reasons": reasons,
        "response_headers": response_headers,
    }


def render_proxy_manifest(
    routes: list[dict[str, Any]],
    cors_policy: dict[str, Any] | None = None,
    listen_host: str = "localhost",
    listen_port: int = 8080,
) -> dict[str, Any]:
    """Emit a normalized declarative JSON gateway manifest."""
    if not (1 <= listen_port <= 65535):
        raise ValueError("listen_port must be between 1 and 65535")

    policy = cors_policy or {}
    route_audit = audit_proxy_routes(routes)
    cors_audit = audit_cors_policy(policy) if policy else {"valid": True, "findings": [], "security_score": 100}

    sorted_routes = sorted(
        [
            {
                "prefix": (str(r.get("prefix", "/")).strip().rstrip("/") or "/"),
                "upstream": str(r.get("upstream", "")).strip(),
                "strip_prefix": bool(r.get("strip_prefix", False)),
                "timeout_ms": int(r.get("timeout_ms", 15000)),
            }
            for r in routes
            if isinstance(r, dict)
        ],
        key=lambda item: (-len(item["prefix"]), item["prefix"]),
    )

    ready = route_audit["valid"] and cors_audit["valid"]
    return {
        "schema_version": "1.0",
        "plugin_id": PLUGIN_ID,
        "listen": {"host": listen_host.strip() or "localhost", "port": listen_port},
        "apply_ready": ready,
        "routes": sorted_routes,
        "cors_policy": policy,
        "route_valid": route_audit["valid"],
        "cors_valid": cors_audit["valid"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the host service proxy linter."""
    args = arguments or {}
    if name == "audit_cors_policy":
        return audit_cors_policy(policy=args["policy"])
    if name == "audit_proxy_routes":
        return audit_proxy_routes(routes=args["routes"])
    if name == "simulate_cors_preflight":
        return simulate_cors_preflight(
            policy=args["policy"],
            origin=args["origin"],
            method=args["method"],
            headers=args.get("headers"),
        )
    if name == "render_proxy_manifest":
        return render_proxy_manifest(
            routes=args["routes"],
            cors_policy=args.get("cors_policy"),
            listen_host=args.get("listen_host", "localhost"),
            listen_port=int(args.get("listen_port", 8080)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-Boundary Local API & CORS Config Linter")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
