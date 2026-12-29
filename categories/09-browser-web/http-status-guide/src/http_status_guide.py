"""Pure-stdlib HTTP status code reference and REST response-semantics validator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-http-status-guide"

_STATUS_DB: dict[int, dict[str, Any]] = {
    200: {"name": "OK", "class": "2xx", "cacheable": True, "retryable": False, "allows_body": True, "required_headers": [], "recommended_headers": ["Content-Type"], "summary": "Standard successful response for GET/PUT/PATCH/POST with body.", "avoid": "Avoid returning 200 with an error JSON payload."},
    201: {"name": "Created", "class": "2xx", "cacheable": False, "retryable": False, "allows_body": True, "required_headers": [], "recommended_headers": ["Location", "Content-Type"], "summary": "Resource successfully created.", "avoid": "Avoid on idempotent GET requests."},
    202: {"name": "Accepted", "class": "2xx", "cacheable": False, "retryable": False, "allows_body": True, "required_headers": [], "recommended_headers": ["Location", "Retry-After"], "summary": "Request accepted for asynchronous processing.", "avoid": "Provide a status-polling URI or job ID."},
    204: {"name": "No Content", "class": "2xx", "cacheable": False, "retryable": False, "allows_body": False, "required_headers": [], "recommended_headers": [], "summary": "Success with no response body (DELETE/PUT/PATCH).", "avoid": "Must NOT include a message body."},
    206: {"name": "Partial Content", "class": "2xx", "cacheable": True, "retryable": False, "allows_body": True, "required_headers": ["Content-Range"], "recommended_headers": ["ETag", "Cache-Control"], "summary": "Successful range request response.", "avoid": "Always include Content-Range header."},
    301: {"name": "Moved Permanently", "class": "3xx", "cacheable": True, "retryable": False, "allows_body": True, "required_headers": ["Location"], "recommended_headers": ["Cache-Control"], "summary": "Permanent redirect; prefer 308 if non-GET methods must be kept.", "avoid": "Missing Location breaks clients."},
    304: {"name": "Not Modified", "class": "3xx", "cacheable": True, "retryable": False, "allows_body": False, "required_headers": [], "recommended_headers": ["ETag", "Cache-Control"], "summary": "Cached representation is still valid.", "avoid": "Must NOT include a message body."},
    308: {"name": "Permanent Redirect", "class": "3xx", "cacheable": True, "retryable": False, "allows_body": True, "required_headers": ["Location"], "recommended_headers": ["Cache-Control"], "summary": "Permanent redirect preserving HTTP method and body.", "avoid": "Ensure Location is a valid URI."},
    400: {"name": "Bad Request", "class": "4xx", "cacheable": False, "retryable": False, "allows_body": True, "required_headers": [], "recommended_headers": ["Content-Type"], "summary": "Malformed syntax, invalid JSON, or missing required parameter.", "avoid": "Do not use for auth failures (401/403) or rate limits (429)."},
    401: {"name": "Unauthorized", "class": "4xx", "cacheable": False, "retryable": False, "allows_body": True, "required_headers": ["WWW-Authenticate"], "recommended_headers": ["Content-Type"], "summary": "Authentication is missing or invalid.", "avoid": "Use 403 when authenticated user lacks permission."},
    403: {"name": "Forbidden", "class": "4xx", "cacheable": False, "retryable": False, "allows_body": True, "required_headers": [], "recommended_headers": ["Content-Type"], "summary": "Authenticated client lacks permission for this resource.", "avoid": "Do not confuse with 401 unauthenticated."},
    404: {"name": "Not Found", "class": "4xx", "cacheable": True, "retryable": False, "allows_body": True, "required_headers": [], "recommended_headers": ["Content-Type"], "summary": "Resource does not exist (or hidden for privacy).", "avoid": "Use 410 if permanently removed and clients should forget it."},
    405: {"name": "Method Not Allowed", "class": "4xx", "cacheable": True, "retryable": False, "allows_body": True, "required_headers": ["Allow"], "recommended_headers": ["Content-Type"], "summary": "HTTP method not supported for target resource.", "avoid": "RFC 9110 requires the Allow header listing valid methods."},
    409: {"name": "Conflict", "class": "4xx", "cacheable": False, "retryable": False, "allows_body": True, "required_headers": [], "recommended_headers": ["Content-Type"], "summary": "State conflict (duplicate unique key, ETag version mismatch).", "avoid": "Explain which field or precondition conflicted."},
    410: {"name": "Gone", "class": "4xx", "cacheable": True, "retryable": False, "allows_body": True, "required_headers": [], "recommended_headers": ["Content-Type"], "summary": "Resource permanently removed with no forwarding address.", "avoid": "Use 301/308 if moved to a replacement URL."},
    413: {"name": "Content Too Large", "class": "4xx", "cacheable": False, "retryable": False, "allows_body": True, "required_headers": [], "recommended_headers": ["Content-Type"], "summary": "Request payload exceeds server limit.", "avoid": "Include the maximum accepted size in error details."},
    422: {"name": "Unprocessable Content", "class": "4xx", "cacheable": False, "retryable": False, "allows_body": True, "required_headers": [], "recommended_headers": ["Content-Type"], "summary": "Well-formed syntax but semantic/business validation failed.", "avoid": "Use 400 for broken JSON or unparseable syntax."},
    429: {"name": "Too Many Requests", "class": "4xx", "cacheable": False, "retryable": True, "allows_body": True, "required_headers": [], "recommended_headers": ["Retry-After", "Content-Type"], "summary": "Rate limit exceeded; retry after backoff.", "avoid": "Include Retry-After header whenever possible."},
    500: {"name": "Internal Server Error", "class": "5xx", "cacheable": False, "retryable": True, "allows_body": True, "required_headers": [], "recommended_headers": ["Content-Type"], "summary": "Unexpected server failure.", "avoid": "Never leak internal stack traces or secrets."},
    502: {"name": "Bad Gateway", "class": "5xx", "cacheable": False, "retryable": True, "allows_body": True, "required_headers": [], "recommended_headers": ["Content-Type"], "summary": "Upstream server returned an invalid response.", "avoid": "Use 504 specifically for upstream timeouts."},
    503: {"name": "Service Unavailable", "class": "5xx", "cacheable": False, "retryable": True, "allows_body": True, "required_headers": [], "recommended_headers": ["Retry-After", "Content-Type"], "summary": "Temporary overload or maintenance window.", "avoid": "Emit Retry-After to pace client retries."},
    504: {"name": "Gateway Timeout", "class": "5xx", "cacheable": False, "retryable": True, "allows_body": True, "required_headers": [], "recommended_headers": ["Content-Type"], "summary": "Upstream service timed out.", "avoid": "Only auto-retry idempotent requests unless keyed."},
}

_SCENARIOS: dict[str, int] = {
    "ok": 200,
    "created": 201,
    "async_accepted": 202,
    "deleted_no_body": 204,
    "not_modified": 304,
    "permanent_redirect": 308,
    "malformed_request": 400,
    "unauthenticated": 401,
    "forbidden": 403,
    "not_found": 404,
    "method_not_allowed": 405,
    "conflict": 409,
    "gone": 410,
    "payload_too_large": 413,
    "validation_failed": 422,
    "rate_limited": 429,
    "server_error": 500,
    "bad_gateway": 502,
    "maintenance": 503,
    "upstream_timeout": 504,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "explain_status_code",
        "description": "Explain RFC 9110 semantics, cacheability, retryability, and headers for an HTTP status code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "integer"},
            },
            "required": ["status"],
        },
    },
    {
        "name": "validate_response_spec",
        "description": "Validate a single HTTP response spec for required/recommended headers, body rules, and method semantics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "method": {"type": "string"},
                "status": {"type": "integer"},
                "headers": {"type": "object"},
                "body": {},
                "has_body": {"type": "boolean"},
            },
            "required": ["method", "status"],
        },
    },
    {
        "name": "audit_api_endpoint_matrix",
        "description": "Audit a list of REST endpoint definitions for status semantics and error-envelope consistency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["endpoints"],
        },
    },
    {
        "name": "suggest_status_code",
        "description": "Recommend the canonical HTTP status code for a named API scenario.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario": {"type": "string"},
            },
            "required": ["scenario"],
        },
    },
    {
        "name": "compare_status_codes",
        "description": "Compare two HTTP status codes side by side.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code_a": {"type": "integer"},
                "code_b": {"type": "integer"},
            },
            "required": ["code_a", "code_b"],
        },
    },
]


def explain_status_code(status: int) -> dict[str, Any]:
    """Return RFC 9110 metadata and guidance for an HTTP status code."""
    code = int(status)
    if code not in _STATUS_DB:
        raise ValueError(f"Status code {code} not in reference catalog. Supported: {sorted(_STATUS_DB)}")
    return {"status": code, **_STATUS_DB[code]}


def validate_response_spec(
    method: str,
    status: int,
    headers: dict[str, Any] | None = None,
    body: Any = None,
    has_body: bool | None = None,
) -> dict[str, Any]:
    """Audit a single HTTP response spec against RFC 9110 semantics."""
    m = str(method).strip().upper()
    code = int(status)
    if code not in _STATUS_DB:
        raise ValueError(f"Unsupported status code: {code}")
    meta = _STATUS_DB[code]
    hdr_map = {str(k).strip().lower(): str(v).strip() for k, v in (headers or {}).items()}
    body_present = has_body if has_body is not None else (body is not None and body != "")
    findings: list[dict[str, str]] = []

    if not meta["allows_body"] and body_present:
        findings.append({"severity": "error", "code": "forbidden_body", "message": f"HTTP {code} must NOT include a response body"})

    for req_h in meta["required_headers"]:
        if req_h.lower() not in hdr_map:
            findings.append({"severity": "error", "code": "missing_required_header", "message": f"HTTP {code} requires header '{req_h}'"})

    for rec_h in meta["recommended_headers"]:
        if rec_h.lower() not in hdr_map:
            findings.append({"severity": "warning", "code": "missing_recommended_header", "message": f"HTTP {code} recommends header '{rec_h}'"})

    if code == 201 and m == "GET":
        findings.append({"severity": "warning", "code": "unusual_method_status", "message": "GET normally returns 200 rather than 201 Created"})
    if code == 200 and isinstance(body, dict):
        if body.get("error") or body.get("success") is False:
            findings.append({"severity": "warning", "code": "error_in_200_body", "message": "Avoid wrapping errors inside HTTP 200; use an appropriate 4xx/5xx status"})
    if code >= 400 and isinstance(body, dict):
        if not any(k in body for k in ("error", "message", "code", "detail", "title")):
            findings.append({"severity": "info", "code": "sparse_error_envelope", "message": "Error response body should include code/message/detail fields"})

    weights = {"error": 25, "warning": 8, "info": 3}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    verdict = "invalid" if any(f["severity"] == "error" for f in findings) else "warning" if findings else "valid"
    return {
        "method": m,
        "status": code,
        "verdict": verdict,
        "score": score,
        "finding_count": len(findings),
        "findings": findings,
    }


def audit_api_endpoint_matrix(endpoints: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit a collection of REST endpoints for semantics and error consistency."""
    if not isinstance(endpoints, list) or not endpoints:
        raise ValueError("endpoints must be a non-empty list of objects")
    endpoint_reports: list[dict[str, Any]] = []
    error_key_shapes: set[tuple[str, ...]] = set()
    total_errors = 0
    total_warnings = 0

    for ep in endpoints:
        if not isinstance(ep, dict):
            raise ValueError("each endpoint must be an object")
        method = str(ep.get("method", "GET")).upper()
        path = str(ep.get("path", "/"))
        responses = ep.get("responses") or []
        ep_findings: list[dict[str, Any]] = []
        statuses = set()
        for resp in responses:
            code = int(resp["status"])
            statuses.add(code)
            body = resp.get("body")
            rep = validate_response_spec(method, code, headers=resp.get("headers"), body=body, has_body=resp.get("has_body"))
            for f in rep["findings"]:
                ep_findings.append({"status": code, **f})
            if code >= 400 and isinstance(body, dict):
                error_key_shapes.add(tuple(sorted(body.keys())))
        if not any(s >= 400 for s in statuses):
            ep_findings.append({"status": 0, "severity": "warning", "code": "missing_error_responses", "message": "Endpoint declares no 4xx/5xx error responses"})
        errs = sum(1 for f in ep_findings if f["severity"] == "error")
        warns = sum(1 for f in ep_findings if f["severity"] == "warning")
        total_errors += errs
        total_warnings += warns
        endpoint_reports.append({
            "method": method,
            "path": path,
            "status_codes": sorted(statuses),
            "error_count": errs,
            "warning_count": warns,
            "findings": ep_findings,
        })

    inconsistent_envelope = len(error_key_shapes) > 1
    score = max(0, 100 - total_errors * 20 - total_warnings * 6 - (10 if inconsistent_envelope else 0))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "endpoint_count": len(endpoints),
        "error_envelope_consistent": not inconsistent_envelope,
        "error_envelope_shapes": [list(s) for s in sorted(error_key_shapes)],
        "score": score,
        "grade": grade,
        "endpoints": endpoint_reports,
    }


def suggest_status_code(scenario: str) -> dict[str, Any]:
    """Recommend an HTTP status code for a given scenario key."""
    key = scenario.strip().lower().replace("-", "_").replace(" ", "_")
    if key not in _SCENARIOS:
        raise ValueError(f"Unknown scenario '{scenario}'. Supported: {sorted(_SCENARIOS)}")
    code = _SCENARIOS[key]
    return {"scenario": key, **explain_status_code(code)}


def compare_status_codes(code_a: int, code_b: int) -> dict[str, Any]:
    """Compare two HTTP status codes side by side."""
    a = explain_status_code(code_a)
    b = explain_status_code(code_b)
    diffs = [
        field for field in ("class", "cacheable", "retryable", "allows_body", "required_headers")
        if a[field] != b[field]
    ]
    return {
        "code_a": a,
        "code_b": b,
        "differing_fields": diffs,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "explain_status_code":
            res = explain_status_code(int(args["status"]))
        elif tool_name == "validate_response_spec":
            res = validate_response_spec(
                method=args["method"],
                status=int(args["status"]),
                headers=args.get("headers"),
                body=args.get("body"),
                has_body=args.get("has_body"),
            )
        elif tool_name == "audit_api_endpoint_matrix":
            res = audit_api_endpoint_matrix(args["endpoints"])
        elif tool_name == "suggest_status_code":
            res = suggest_status_code(str(args["scenario"]))
        elif tool_name == "compare_status_codes":
            res = compare_status_codes(int(args["code_a"]), int(args["code_b"]))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTTP status semantics guide")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
