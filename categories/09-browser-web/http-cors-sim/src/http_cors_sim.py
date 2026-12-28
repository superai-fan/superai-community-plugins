"""Offline HTTP CORS preflight and simple-request browser policy simulator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-http-cors-sim"

_SIMPLE_METHODS = {"GET", "HEAD", "POST"}
_SIMPLE_CONTENT_TYPES = {
    "application/x-www-form-urlencoded",
    "multipart/form-data",
    "text/plain",
}
_SAFELISTED_HEADERS = {
    "accept",
    "accept-language",
    "content-language",
    "content-type",
    "range",
}
_DEFAULT_EXPOSED_HEADERS = {
    "cache-control",
    "content-language",
    "content-length",
    "content-type",
    "expires",
    "last-modified",
    "pragma",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_cors_request",
        "description": "Classify an HTTP request as same-origin, CORS simple request, or preflight-required.",
        "inputSchema": {
            "type": "object",
            "properties": {"request": {"type": "object"}},
            "required": ["request"],
        },
    },
    {
        "name": "simulate_preflight",
        "description": "Evaluate an OPTIONS preflight request against server Access-Control-* response headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request": {"type": "object"},
                "policy": {"type": "object"},
            },
            "required": ["request", "policy"],
        },
    },
    {
        "name": "simulate_cors_request",
        "description": "Simulate end-to-end browser CORS allow/block outcome including credential rules and exposed headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request": {"type": "object"},
                "policy": {"type": "object"},
            },
            "required": ["request", "policy"],
        },
    },
    {
        "name": "audit_cors_policy",
        "description": "Audit server CORS policy headers for wildcard-credential conflicts, missing Vary, and overly broad rules.",
        "inputSchema": {
            "type": "object",
            "properties": {"policy": {"type": "object"}},
            "required": ["policy"],
        },
    },
    {
        "name": "cors_matrix_test",
        "description": "Batch-evaluate multiple request test cases against a single CORS policy configuration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {"type": "array"},
                "policy": {"type": "object"},
            },
            "required": ["cases", "policy"],
        },
    },
]


def _extract_origin(url: str) -> str:
    parsed = urlsplit(url.strip())
    if not parsed.scheme or not parsed.netloc:
        raise ValueError(f"Invalid URL/origin: {url}")
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    port = parsed.port
    default_port = 443 if scheme == "https" else (80 if scheme == "http" else None)
    if port and port != default_port:
        return f"{scheme}://{host}:{port}"
    return f"{scheme}://{host}"


def _norm_list(value: Any, upper: bool = False) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items = [x.strip() for x in value.split(",") if x.strip()]
    elif isinstance(value, list):
        items = [str(x).strip() for x in value if str(x).strip()]
    else:
        raise ValueError("Expected string or list of strings")
    return [x.upper() if upper else x.lower() for x in items]


def _classify_request(req: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(req, dict):
        raise ValueError("request must be an object")
    origin_raw = str(req.get("origin", "")).strip()
    target_raw = str(req.get("target", "")).strip()
    if not origin_raw or not target_raw:
        raise ValueError("request requires origin and target")
    origin = _extract_origin(origin_raw)
    target_origin = _extract_origin(target_raw)
    method = str(req.get("method", "GET")).strip().upper()
    raw_headers = req.get("headers") or {}
    if not isinstance(raw_headers, dict):
        raise ValueError("request.headers must be an object")
    headers = {str(k).strip().lower(): str(v).strip() for k, v in raw_headers.items()}

    if origin == target_origin:
        return {
            "origin": origin,
            "target_origin": target_origin,
            "method": method,
            "kind": "same-origin",
            "requires_preflight": False,
            "reasons": [],
            "non_simple_headers": [],
        }

    reasons: list[str] = []
    non_simple: list[str] = []
    if method not in _SIMPLE_METHODS:
        reasons.append(f"Method {method} is not a CORS simple method.")
    for h_name, h_val in headers.items():
        if h_name not in _SAFELISTED_HEADERS:
            non_simple.append(h_name)
            reasons.append(f"Header '{h_name}' is not CORS-safelisted.")
        elif h_name == "content-type":
            media = h_val.split(";", 1)[0].strip().lower()
            if media and media not in _SIMPLE_CONTENT_TYPES:
                non_simple.append(h_name)
                reasons.append(f"Content-Type '{media}' triggers preflight.")

    req_preflight = bool(reasons)
    return {
        "origin": origin,
        "target_origin": target_origin,
        "method": method,
        "kind": "preflight" if req_preflight else "simple",
        "requires_preflight": req_preflight,
        "reasons": reasons,
        "non_simple_headers": sorted(set(non_simple)),
    }


def _check_origin_match(req_origin: str, allow_origin_val: str, with_creds: bool, allow_creds: bool) -> tuple[bool, str | None]:
    if not allow_origin_val:
        return False, "Missing Access-Control-Allow-Origin header."
    if allow_origin_val == "*":
        if with_creds or allow_creds:
            return False, "Wildcard Access-Control-Allow-Origin '*' cannot be used with credentials."
        return True, None
    allowed_norm = _extract_origin(allow_origin_val) if "://" in allow_origin_val else allow_origin_val.lower()
    if allowed_norm != req_origin:
        return False, f"Origin '{req_origin}' does not match Access-Control-Allow-Origin '{allow_origin_val}'."
    if with_creds and not allow_creds:
        return False, "Request includes credentials but Access-Control-Allow-Credentials is not true."
    return True, None


def _simulate_preflight(args: dict[str, Any]) -> dict[str, Any]:
    req = args.get("request")
    policy = args.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    info = _classify_request(req)
    if info["kind"] == "same-origin":
        return {"allowed": True, "skipped_same_origin": True, "errors": [], "max_age": None}

    allow_origin = str(policy.get("allow_origin", "")).strip()
    allow_creds = bool(policy.get("allow_credentials", False))
    with_creds = bool(req.get("credentials", False))
    allow_methods = _norm_list(policy.get("allow_methods"), upper=True)
    allow_headers = _norm_list(policy.get("allow_headers"), upper=False)
    max_age = policy.get("max_age")

    errors: list[str] = []
    ok_origin, origin_err = _check_origin_match(info["origin"], allow_origin, with_creds, allow_creds)
    if not ok_origin and origin_err:
        errors.append(origin_err)

    method = info["method"]
    if method not in _SIMPLE_METHODS:
        if "*" in allow_methods and (with_creds or allow_creds):
            errors.append("Wildcard Access-Control-Allow-Methods '*' is invalid with credentials.")
        elif method not in allow_methods and "*" not in allow_methods:
            errors.append(f"Method '{method}' is not listed in Access-Control-Allow-Methods.")

    for hdr in info["non_simple_headers"]:
        if "*" in allow_headers and (with_creds or allow_creds):
            errors.append(f"Wildcard Access-Control-Allow-Headers '*' cannot authorize '{hdr}' with credentials.")
        elif hdr not in allow_headers and "*" not in allow_headers:
            errors.append(f"Request header '{hdr}' is not listed in Access-Control-Allow-Headers.")

    return {
        "allowed": len(errors) == 0,
        "origin": info["origin"],
        "method": method,
        "requested_headers": info["non_simple_headers"],
        "max_age": max_age,
        "errors": errors,
    }


def _classify_cors_request(args: dict[str, Any]) -> dict[str, Any]:
    return _classify_request(args.get("request"))


def _simulate_cors_request(args: dict[str, Any]) -> dict[str, Any]:
    req = args.get("request")
    policy = args.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    info = _classify_request(req)
    read_headers = _norm_list(req.get("read_response_headers"), upper=False)

    if info["kind"] == "same-origin":
        return {
            "allowed": True,
            "kind": "same-origin",
            "preflight": None,
            "errors": [],
            "readable_headers": read_headers,
            "blocked_response_headers": [],
        }

    errors: list[str] = []
    preflight_res = None
    if info["requires_preflight"]:
        preflight_res = _simulate_preflight({"request": req, "policy": policy})
        if not preflight_res["allowed"]:
            return {
                "allowed": False,
                "kind": "preflight",
                "preflight": preflight_res,
                "errors": preflight_res["errors"],
                "readable_headers": [],
                "blocked_response_headers": read_headers,
            }

    allow_origin = str(policy.get("allow_origin", "")).strip()
    allow_creds = bool(policy.get("allow_credentials", False))
    with_creds = bool(req.get("credentials", False))
    ok_origin, origin_err = _check_origin_match(info["origin"], allow_origin, with_creds, allow_creds)
    if not ok_origin and origin_err:
        errors.append(origin_err)

    exposed = set(_norm_list(policy.get("expose_headers"), upper=False))
    wildcard_expose = "*" in exposed and not (with_creds or allow_creds)
    readable: list[str] = []
    blocked_hdrs: list[str] = []
    for rh in read_headers:
        if rh in _DEFAULT_EXPOSED_HEADERS or rh in exposed or wildcard_expose:
            readable.append(rh)
        else:
            blocked_hdrs.append(rh)

    return {
        "allowed": len(errors) == 0,
        "kind": info["kind"],
        "preflight": preflight_res,
        "errors": errors,
        "readable_headers": readable,
        "blocked_response_headers": blocked_hdrs,
    }


def _audit_cors_policy(args: dict[str, Any]) -> dict[str, Any]:
    policy = args.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    allow_origin = str(policy.get("allow_origin", "")).strip()
    allow_creds = bool(policy.get("allow_credentials", False))
    allow_methods = _norm_list(policy.get("allow_methods"), upper=True)
    allow_headers = _norm_list(policy.get("allow_headers"), upper=False)
    vary_tokens = _norm_list(policy.get("vary"), upper=False)
    max_age = policy.get("max_age")

    findings: list[dict[str, Any]] = []
    penalty = 0

    if allow_origin == "*" and allow_creds:
        findings.append({"code": "wildcard_origin_with_credentials", "severity": "high", "message": "Access-Control-Allow-Origin: * combined with Allow-Credentials: true is rejected by browsers."})
        penalty += 35
    elif allow_origin == "*":
        findings.append({"code": "wildcard_allow_origin", "severity": "low", "message": "Wildcard origin allows any site to read responses; acceptable only for public data."})
        penalty += 6
    elif allow_origin.startswith("http://") and "example" not in allow_origin:
        findings.append({"code": "insecure_http_origin", "severity": "medium", "message": "Allowing plain HTTP origin weakens transport security."})
        penalty += 12

    if allow_origin and allow_origin != "*" and "origin" not in vary_tokens:
        findings.append({"code": "missing_vary_origin", "severity": "medium", "message": "Specific Allow-Origin without Vary: Origin risks cross-origin cache poisoning."})
        penalty += 14

    if "*" in allow_methods:
        findings.append({"code": "wildcard_allow_methods", "severity": "medium", "message": "Explicitly enumerate allowed HTTP methods instead of '*'."})
        penalty += 10
    if "*" in allow_headers:
        findings.append({"code": "wildcard_allow_headers", "severity": "medium", "message": "Explicitly enumerate allowed request headers instead of '*'."})
        penalty += 10
    if allow_origin == "*" and "DELETE" in allow_methods:
        findings.append({"code": "destructive_method_on_wildcard", "severity": "high", "message": "Wildcard origin paired with DELETE permits destructive cross-origin calls."})
        penalty += 20
    if isinstance(max_age, int) and max_age > 86400:
        findings.append({"code": "excessive_preflight_max_age", "severity": "low", "message": f"max_age {max_age}s exceeds typical browser cap (86400s)."})
        penalty += 4

    return {
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _cors_matrix_test(args: dict[str, Any]) -> dict[str, Any]:
    cases = args.get("cases")
    policy = args.get("policy")
    if not isinstance(cases, list) or not isinstance(policy, dict):
        raise ValueError("cases must be a list and policy must be an object")
    results: list[dict[str, Any]] = []
    mismatches = 0
    for idx, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            raise ValueError(f"case #{idx} must be an object")
        verdict = _simulate_cors_request({"request": case, "policy": policy})
        expected = case.get("expect_allowed")
        matched = (verdict["allowed"] == expected) if isinstance(expected, bool) else None
        if matched is False:
            mismatches += 1
        results.append(
            {
                "index": idx,
                "name": case.get("name", f"case-{idx}"),
                "allowed": verdict["allowed"],
                "kind": verdict["kind"],
                "matched_expectation": matched,
                "errors": verdict["errors"],
            }
        )
    return {
        "case_count": len(results),
        "allowed_count": sum(1 for r in results if r["allowed"]),
        "blocked_count": sum(1 for r in results if not r["allowed"]),
        "mismatch_count": mismatches,
        "results": results,
    }


_HANDLERS = {
    "classify_cors_request": _classify_cors_request,
    "simulate_preflight": _simulate_preflight,
    "simulate_cors_request": _simulate_cors_request,
    "audit_cors_policy": _audit_cors_policy,
    "cors_matrix_test": _cors_matrix_test,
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
    parser = argparse.ArgumentParser(description="Offline HTTP CORS policy simulator.")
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
