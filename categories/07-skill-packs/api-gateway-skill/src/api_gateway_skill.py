"""Offline API gateway and BFF design-review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-api-gateway-skill"

_AUTH_MODES = {"jwt", "oidc", "mtls", "api_key_plus_hmac", "none"}
_VERSIONING_MODES = {"path", "header", "query", "media_type"}
_IDEMPOTENT_METHODS = {"GET", "HEAD", "PUT", "DELETE", "OPTIONS"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_auth_and_cors",
        "description": "Audit gateway auth offloading, header sanitization, and CORS policies.",
        "input_schema": {
            "type": "object",
            "properties": {
                "auth_mode": {"type": "string"},
                "public_unauth_intended": {"type": "boolean"},
                "validates_audience": {"type": "boolean"},
                "strips_internal_headers": {"type": "boolean"},
                "cors_origins": {"type": "array", "items": {"type": "string"}},
                "cors_allow_credentials": {"type": "boolean"},
                "logs_redact_auth_headers": {"type": "boolean"},
            },
            "required": ["auth_mode"],
        },
    },
    {
        "name": "audit_rate_limits",
        "description": "Audit route rate limits, burst bounds, scoping keys, and Retry-After.",
        "input_schema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "audit_routing_resilience",
        "description": "Check upstream timeouts, circuit breakers, retries, versioning, and tracing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
                "versioning_mode": {"type": "string"},
                "propagates_traceparent": {"type": "boolean"},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "build_gateway_checklist",
        "description": "Generate a tailored API gateway or BFF design-review checklist.",
        "input_schema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string"},
                "browser_clients": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "render_gateway_review",
        "description": "Render a Markdown API gateway & BFF design-review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "gateway_name": {"type": "string"},
                "auth_cors": {"type": "object"},
                "rate_limit_routes": {"type": "array", "items": {"type": "object"}},
                "resilience": {"type": "object"},
            },
            "required": ["gateway_name"],
        },
    },
]


def _audit_auth_and_cors(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("auth_mode", "")).strip().lower()
    if mode not in _AUTH_MODES:
        raise ValueError(f"auth_mode must be one of {sorted(_AUTH_MODES)}")
    public_ok = bool(args.get("public_unauth_intended", False))
    val_aud = bool(args.get("validates_audience", False))
    strip_hdrs = bool(args.get("strips_internal_headers", False))
    origins = [str(o).strip() for o in args.get("cors_origins", []) if str(o).strip()]
    allow_creds = bool(args.get("cors_allow_credentials", False))
    redact_logs = bool(args.get("logs_redact_auth_headers", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if mode == "none" and not public_ok:
        blockers.append("Gateway route has auth_mode='none' without public_unauth_intended=True.")
    if mode in {"jwt", "oidc"} and not val_aud:
        blockers.append(f"Auth mode '{mode}' must validate issuer and audience claims.")
    if not strip_hdrs:
        blockers.append("Gateway must strip untrusted client-supplied internal identity headers.")
    if "*" in origins and allow_creds:
        blockers.append("Wildcard CORS origin '*' cannot be combined with allow_credentials=True.")
    elif "*" in origins:
        warnings.append("Wildcard CORS origin '*' exposes responses to any origin; restrict if non-public.")
    for orig in origins:
        if orig.startswith("http://") and "localhost" not in orig and ".local" not in orig:
            warnings.append(f"Non-TLS CORS origin detected: '{orig}'.")
    if not redact_logs:
        blockers.append("Gateway access logs must redact Authorization/Cookie credentials.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "auth_mode": mode,
        "cors_origins_count": len(origins),
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_rate_limits(args: dict[str, Any]) -> dict[str, Any]:
    routes = args.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for item in routes:
        if not isinstance(item, dict) or not item.get("path"):
            raise ValueError("each route requires a path")
        path = str(item["path"]).strip()
        limit_min = int(item.get("limit_per_min", 0))
        burst = int(item.get("burst", 0))
        scoped_by = str(item.get("scoped_by", "")).strip().lower()
        retry_after = bool(item.get("returns_retry_after", False))

        issues: list[str] = []
        if limit_min <= 0:
            issues.append("missing_rate_limit")
            blockers.append(f"Route '{path}' has no positive limit_per_min configured.")
        if not scoped_by:
            issues.append("missing_limit_scope")
            warnings.append(f"Route '{path}' should scope rate limits by tenant, user, or api_key.")
        if burst > max(limit_min, 1) * 2:
            issues.append("excessive_burst")
            warnings.append(f"Route '{path}' burst ({burst}) exceeds 2x limit_per_min ({limit_min}).")
        if not retry_after:
            issues.append("missing_retry_after")
            warnings.append(f"Route '{path}' should emit HTTP 429 with Retry-After header.")

        details.append({"path": path, "limit_per_min": limit_min, "burst": burst, "scoped_by": scoped_by or "none", "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_routes": len(routes),
        "blockers": blockers,
        "warnings": warnings,
        "routes": details,
    }


def _audit_routing_resilience(args: dict[str, Any]) -> dict[str, Any]:
    routes = args.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")
    ver_mode = str(args.get("versioning_mode", "path")).strip().lower()
    traceparent = bool(args.get("propagates_traceparent", False))

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    if ver_mode not in _VERSIONING_MODES:
        warnings.append(f"Unrecognized versioning_mode '{ver_mode}'; prefer {sorted(_VERSIONING_MODES)}.")
    if not traceparent:
        warnings.append("Enable W3C traceparent propagation across gateway hops for distributed tracing.")

    for item in routes:
        if not isinstance(item, dict) or not item.get("path"):
            raise ValueError("each route requires a path")
        path = str(item["path"]).strip()
        method = str(item.get("method", "GET")).strip().upper()
        timeout_ms = int(item.get("timeout_ms", 0))
        cb = bool(item.get("circuit_breaker", False))
        retries = int(item.get("retries", 0))

        issues: list[str] = []
        if timeout_ms <= 0:
            issues.append("missing_timeout")
            blockers.append(f"Route '{method} {path}' lacks an explicit upstream timeout_ms.")
        elif timeout_ms > 30000:
            issues.append("long_timeout")
            warnings.append(f"Route '{method} {path}' timeout ({timeout_ms}ms) > 30000ms.")
        if not cb:
            issues.append("missing_circuit_breaker")
            warnings.append(f"Route '{method} {path}' lacks circuit breaker protection.")
        if retries > 0 and method not in _IDEMPOTENT_METHODS:
            issues.append("unsafe_non_idempotent_retry")
            blockers.append(f"Route '{method} {path}' retries a non-idempotent method without idempotency key.")
        elif retries > 3:
            issues.append("excessive_retries")
            warnings.append(f"Route '{method} {path}' retries={retries} risks retry storms (cap at 1-2).")

        details.append({"route": f"{method} {path}", "timeout_ms": timeout_ms, "circuit_breaker": cb, "retries": retries, "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "versioning_mode": ver_mode,
        "propagates_traceparent": traceparent,
        "blockers": blockers,
        "warnings": warnings,
        "routes": details,
    }


def _build_gateway_checklist(args: dict[str, Any]) -> dict[str, Any]:
    profile = str(args.get("profile", "public_api")).strip().lower()
    browser = bool(args.get("browser_clients", True))

    items = [
        {"id": "GW1", "item": "Auth verified at edge; spoofable internal identity headers stripped."},
        {"id": "GW2", "item": "Explicit upstream timeouts and circuit breakers configured per route."},
        {"id": "GW3", "item": "Retries restricted to idempotent methods (or idempotency-key guarded writes)."},
        {"id": "GW4", "item": "W3C traceparent propagated and sensitive headers redacted from access logs."},
    ]
    if profile == "public_api":
        items.append({"id": "GW5", "item": "Per-tenant/API-key rate limits emit 429 with Retry-After."})
        items.append({"id": "GW6", "item": "API major version encoded consistently in path or header."})
    if browser:
        items.append({"id": "GW7", "item": "CORS allowlist explicit; never '*' combined with Allow-Credentials."})
    return {"profile": profile, "total_items": len(items), "items": items}


def _render_gateway_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("gateway_name", "")).strip()
    if not name:
        raise ValueError("gateway_name is required")

    sections: list[str] = [f"# API Gateway & BFF Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("auth_cors"), dict):
        r = _audit_auth_and_cors(args["auth_cors"])
        statuses.append(r["status"])
        sections.extend(["## 1. Auth & CORS", f"- Status: **{r['status']}** (mode `{r['auth_mode']}`)", ""])
    if args.get("rate_limit_routes"):
        r = _audit_rate_limits({"routes": args["rate_limit_routes"]})
        statuses.append(r["status"])
        sections.extend(["## 2. Rate Limits", f"- Status: **{r['status']}** (`{r['total_routes']}` routes)", ""])
    if isinstance(args.get("resilience"), dict):
        r = _audit_routing_resilience(args["resilience"])
        statuses.append(r["status"])
        sections.extend(["## 3. Routing, Resilience & Tracing", f"- Status: **{r['status']}** (versioning `{r['versioning_mode']}`, traceparent `{r['propagates_traceparent']}`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "gateway_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_auth_and_cors": _audit_auth_and_cors,
    "audit_rate_limits": _audit_rate_limits,
    "audit_routing_resilience": _audit_routing_resilience,
    "build_gateway_checklist": _build_gateway_checklist,
    "render_gateway_review": _render_gateway_review,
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
    parser = argparse.ArgumentParser(prog="api-gateway-skill")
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
