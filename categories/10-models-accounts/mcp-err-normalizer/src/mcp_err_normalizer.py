"""Offline MCP JSON-RPC 2.0 error-code validator and retry classifier."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mcp-err-normalizer"

STANDARD_ERRORS: dict[int, dict[str, Any]] = {
    -32700: {
        "name": "PARSE_ERROR",
        "category": "protocol",
        "severity": "error",
        "retryable": False,
        "backoff_ms": 0,
        "max_retries": 0,
        "summary": "Invalid JSON received by the server.",
        "hints": [
            "Validate JSON encoding and UTF-8 byte framing before sending.",
            "Ensure newline-delimited stdio payloads do not embed unescaped newlines.",
        ],
    },
    -32600: {
        "name": "INVALID_PAYLOAD",
        "category": "protocol",
        "severity": "error",
        "retryable": False,
        "backoff_ms": 0,
        "max_retries": 0,
        "summary": "The JSON payload is not a valid JSON-RPC 2.0 object.",
        "hints": [
            "Verify jsonrpc is strictly '2.0' and method is a non-empty string.",
            "Confirm id is string, integer, or omitted for notifications.",
        ],
    },
    -32601: {
        "name": "METHOD_NOT_FOUND",
        "category": "routing",
        "severity": "error",
        "retryable": False,
        "backoff_ms": 0,
        "max_retries": 0,
        "summary": "The requested JSON-RPC method does not exist or is unavailable.",
        "hints": [
            "Refresh tools/list or server capabilities to verify supported method names.",
            "Check MCP protocol version compatibility between client and server.",
        ],
    },
    -32602: {
        "name": "INVALID_PARAMS",
        "category": "validation",
        "severity": "warning",
        "retryable": False,
        "backoff_ms": 0,
        "max_retries": 0,
        "summary": "Invalid or missing method parameters.",
        "hints": [
            "Validate arguments against the tool inputSchema before invoking.",
            "Repair malformed types, missing required keys, or out-of-range values.",
        ],
    },
    -32603: {
        "name": "INTERNAL_ERROR",
        "category": "server",
        "severity": "critical",
        "retryable": True,
        "backoff_ms": 500,
        "max_retries": 3,
        "summary": "Internal JSON-RPC or server execution error.",
        "hints": [
            "Inspect server error data or correlation id for root cause.",
            "Retry with jittered exponential backoff if the operation is idempotent.",
        ],
    },
    -32000: {
        "name": "SERVER_ERROR_GENERIC",
        "category": "server",
        "severity": "error",
        "retryable": True,
        "backoff_ms": 400,
        "max_retries": 2,
        "summary": "Unspecified MCP server implementation error.",
        "hints": [
            "Check server logs and stderr diagnostics for additional context.",
            "Apply bounded retry only when the tool call has no side effects.",
        ],
    },
    -32001: {
        "name": "CALL_TIMEOUT",
        "category": "transient",
        "severity": "warning",
        "retryable": True,
        "backoff_ms": 1000,
        "max_retries": 3,
        "summary": "MCP operation timed out before completion.",
        "hints": [
            "Increase per-tool timeout budget or reduce payload size.",
            "Retry with exponential backoff and verify idempotency.",
        ],
    },
    -32002: {
        "name": "RESOURCE_NOT_FOUND",
        "category": "resource",
        "severity": "warning",
        "retryable": False,
        "backoff_ms": 0,
        "max_retries": 0,
        "summary": "Requested MCP resource URI was not found.",
        "hints": [
            "Re-query resources/list to verify the current URI and template parameters.",
            "Confirm the backing resource still exists and is exposed by the server.",
        ],
    },
    -32003: {
        "name": "ACCESS_DENIED",
        "category": "auth",
        "severity": "error",
        "retryable": False,
        "backoff_ms": 0,
        "max_retries": 0,
        "summary": "Permission denied or missing authorization scope.",
        "hints": [
            "Check configured server scopes, roles, and access policy bindings.",
            "Do not retry until permissions or credentials are updated.",
        ],
    },
    -32004: {
        "name": "RATE_LIMITED",
        "category": "rate_limit",
        "severity": "warning",
        "retryable": True,
        "backoff_ms": 2000,
        "max_retries": 4,
        "summary": "Server rate limit or quota threshold exceeded.",
        "hints": [
            "Honor retry-after hints in error data if provided.",
            "Throttle client concurrency and apply exponential backoff with jitter.",
        ],
    },
    -32005: {
        "name": "CONFLICT_STATE",
        "category": "validation",
        "severity": "warning",
        "retryable": False,
        "backoff_ms": 0,
        "max_retries": 0,
        "summary": "Resource state conflict or duplicate operation detected.",
        "hints": [
            "Fetch latest resource state or version token before reapplying changes.",
            "Ensure idempotency keys match only identical payloads.",
        ],
    },
    -32006: {
        "name": "SERVER_UNAVAILABLE",
        "category": "transient",
        "severity": "critical",
        "retryable": True,
        "backoff_ms": 1500,
        "max_retries": 3,
        "summary": "MCP server is overloaded, restarting, or temporarily unavailable.",
        "hints": [
            "Route traffic to a fallback server or open a short circuit breaker.",
            "Wait for health checks to recover before resuming full load.",
        ],
    },
}

_TRANSIENT_PATTERNS = re.compile(
    r"\b(timeout|timed out|temporar(?:y|ily)|unavailable|overloaded|"
    r"rate[\s_-]?limit|too many|try again|econnreset|broken pipe|busy|throttl)\b",
    re.IGNORECASE,
)
_AUTH_PATTERNS = re.compile(
    r"\b(unauthoriz|forbidden|permission denied|access denied|invalid token|expired token|scope)\b",
    re.IGNORECASE,
)
_VALIDATION_PATTERNS = re.compile(
    r"\b(missing required|invalid param|schema|type error|must be|expected|unknown argument|bad value)\b",
    re.IGNORECASE,
)
_RESOURCE_PATTERNS = re.compile(
    r"\b(not found|no such|does not exist|missing resource|unknown uri)\b",
    re.IGNORECASE,
)
_RATE_LIMIT_PATTERNS = re.compile(
    r"\b(rate[\s_-]?limit|quota|too many|429|throttl)\b",
    re.IGNORECASE,
)
_RETRY_AFTER_PATTERN = re.compile(
    r"retry[\s_-]?after[\"']?\s*[:=]\s*(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_VALID_ID_TYPES = (str, int)
_SEVERITY_RANK = {"info": 1, "warning": 2, "error": 3, "critical": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_error",
        "description": (
            "Normalize an MCP JSON-RPC 2.0 error object or full response envelope "
            "into a canonical record with retryability, backoff, and remediation hints."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "error": {"type": "object", "description": "JSON-RPC error object or response envelope."},
                "code": {"type": "integer", "description": "Raw error code when error object is omitted."},
                "message": {"type": "string", "description": "Raw error message when error object is omitted."},
                "data": {"description": "Optional error data payload."},
                "is_idempotent": {
                    "type": "boolean",
                    "default": True,
                    "description": "Whether the failing call is safe to retry.",
                },
            },
        },
    },
    {
        "name": "validate_error_envelope",
        "description": (
            "Validate a JSON-RPC 2.0 error response envelope for structural compliance "
            "and code/message hygiene."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["envelope"],
            "properties": {
                "envelope": {"type": "object", "description": "Full JSON-RPC 2.0 response envelope."},
                "strict_codes": {
                    "type": "boolean",
                    "default": False,
                    "description": "Warn when server-range codes are not in the built-in MCP map.",
                },
            },
        },
    },
    {
        "name": "batch_classify_errors",
        "description": (
            "Normalize and aggregate a batch of MCP JSON-RPC errors, reporting category "
            "counts, retry storm risk, dominant class, and circuit-breaker advice."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["errors"],
            "properties": {
                "errors": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of error objects or response envelopes.",
                },
                "is_idempotent": {
                    "type": "boolean",
                    "default": True,
                    "description": "Default idempotency assumption for retry gating.",
                },
            },
        },
    },
    {
        "name": "list_error_codes",
        "description": (
            "List the built-in registry of standard JSON-RPC 2.0 and MCP server error codes "
            "with optional filtering."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "description": "Filter by category name."},
                "retryable": {"type": "boolean", "description": "Filter by retryable flag."},
                "query": {"type": "string", "description": "Case-insensitive substring search."},
            },
        },
    },
]


def _extract_error_obj(args: dict[str, Any]) -> tuple[dict[str, Any], Any]:
    """Extract (error_dict, envelope_id) from flexible caller input."""
    envelope_id: Any = None
    raw = args.get("error")
    if isinstance(raw, dict):
        if "error" in raw and isinstance(raw["error"], dict):
            envelope_id = raw.get("id")
            err = raw["error"]
        else:
            err = raw
        return err, envelope_id
    if "code" in args:
        err = {
            "code": args.get("code"),
            "message": args.get("message", ""),
        }
        if "data" in args:
            err["data"] = args["data"]
        return err, envelope_id
    raise ValueError("Provide either 'error' (object/envelope) or 'code'.")


def _extract_retry_after_ms(message: str, data: Any) -> int | None:
    """Pull retry-after delay in milliseconds from error data or message text."""
    if isinstance(data, dict):
        for key in ("retry_after_ms", "retryAfterMs"):
            val = data.get(key)
            if isinstance(val, (int, float)) and not isinstance(val, bool) and val >= 0:
                return int(val)
        for key in ("retry_after", "retryAfter", "retry_after_s"):
            val = data.get(key)
            if isinstance(val, (int, float)) and not isinstance(val, bool) and val >= 0:
                return int(val * 1000)
    match = _RETRY_AFTER_PATTERN.search(message or "")
    if match:
        return int(float(match.group(1)) * 1000)
    return None


def _is_valid_jsonrpc_id(value: Any) -> bool:
    """Check JSON-RPC 2.0 id type rules (string, int excluding bool, or None)."""
    if value is None:
        return True
    if isinstance(value, bool):
        return False
    return isinstance(value, _VALID_ID_TYPES)


def _classify_code_space(code: int) -> str:
    """Label the JSON-RPC 2.0 numeric space of an error code."""
    if code in (-32700, -32600, -32601, -32602, -32603):
        return "jsonrpc_standard"
    if -32099 <= code <= -32000:
        return "mcp_server_reserved"
    if -32768 <= code <= -32000:
        return "jsonrpc_predefined_reserved"
    if 400 <= code <= 599:
        return "http_like_custom"
    return "application_custom"


def _infer_from_message(message: str) -> dict[str, Any]:
    """Infer classification metadata from message text for unknown/custom codes."""
    if _RATE_LIMIT_PATTERNS.search(message):
        return {
            "category": "rate_limit",
            "severity": "warning",
            "retryable": True,
            "backoff_ms": 2000,
            "max_retries": 4,
            "hint": "Throttle traffic and honor retry-after delays.",
        }
    if _TRANSIENT_PATTERNS.search(message):
        return {
            "category": "transient",
            "severity": "warning",
            "retryable": True,
            "backoff_ms": 1000,
            "max_retries": 3,
            "hint": "Transient failure detected; retry with jittered exponential backoff.",
        }
    if _AUTH_PATTERNS.search(message):
        return {
            "category": "auth",
            "severity": "error",
            "retryable": False,
            "backoff_ms": 0,
            "max_retries": 0,
            "hint": "Verify authorization policy and token validity before retrying.",
        }
    if _RESOURCE_PATTERNS.search(message):
        return {
            "category": "resource",
            "severity": "warning",
            "retryable": False,
            "backoff_ms": 0,
            "max_retries": 0,
            "hint": "Confirm the target resource identifier exists and is accessible.",
        }
    if _VALIDATION_PATTERNS.search(message):
        return {
            "category": "validation",
            "severity": "warning",
            "retryable": False,
            "backoff_ms": 0,
            "max_retries": 0,
            "hint": "Validate parameters against the declared schema before resending.",
        }
    return {
        "category": "custom",
        "severity": "error",
        "retryable": False,
        "backoff_ms": 0,
        "max_retries": 0,
        "hint": "Inspect custom code documentation and error data before retrying.",
    }


def _normalize_record(err: dict[str, Any], envelope_id: Any, is_idempotent: bool) -> dict[str, Any]:
    """Build canonical normalized error record."""
    raw_code = err.get("code")
    if isinstance(raw_code, bool) or not isinstance(raw_code, int):
        raise ValueError("Error 'code' must be an integer.")
    raw_msg = err.get("message")
    message = raw_msg.strip() if isinstance(raw_msg, str) else ""
    data = err.get("data")
    code_space = _classify_code_space(raw_code)
    inferred_override = False

    if raw_code in STANDARD_ERRORS:
        meta = STANDARD_ERRORS[raw_code]
        canonical_name = meta["name"]
        category = meta["category"]
        severity = meta["severity"]
        retryable = bool(meta["retryable"])
        backoff_ms = int(meta["backoff_ms"])
        max_retries = int(meta["max_retries"])
        hints = list(meta["hints"])
        # Refine generic internal/server errors if message clearly indicates rate limit or auth
        if raw_code in (-32603, -32000) and message:
            inferred = _infer_from_message(message)
            if inferred["category"] in ("rate_limit", "auth", "validation"):
                category = inferred["category"]
                retryable = inferred["retryable"]
                backoff_ms = inferred["backoff_ms"]
                max_retries = inferred["max_retries"]
                hints.insert(0, inferred["hint"])
                inferred_override = True
    else:
        inferred = _infer_from_message(message)
        if code_space == "http_like_custom" and raw_code == 429:
            inferred = {
                "category": "rate_limit",
                "severity": "warning",
                "retryable": True,
                "backoff_ms": 2000,
                "max_retries": 4,
                "hint": "HTTP-like 429 received; back off and honor retry-after.",
            }
        elif code_space == "http_like_custom" and raw_code in (502, 503, 504):
            inferred = {
                "category": "transient",
                "severity": "critical" if raw_code == 503 else "warning",
                "retryable": True,
                "backoff_ms": 1500,
                "max_retries": 3,
                "hint": "Upstream transient status; retry with bounded backoff.",
            }
        elif code_space == "http_like_custom" and raw_code in (401, 403):
            inferred = {
                "category": "auth",
                "severity": "error",
                "retryable": False,
                "backoff_ms": 0,
                "max_retries": 0,
                "hint": "Authorization failure; update scopes or credentials.",
            }
        canonical_name = f"CUSTOM_{abs(raw_code)}" if raw_code < 0 else f"APP_ERROR_{raw_code}"
        category = inferred["category"]
        severity = inferred["severity"]
        retryable = bool(inferred["retryable"])
        backoff_ms = int(inferred["backoff_ms"])
        max_retries = int(inferred["max_retries"])
        hints = [inferred["hint"]]

    retry_after_ms = _extract_retry_after_ms(message, data)
    if retry_after_ms is not None and retryable:
        backoff_ms = max(backoff_ms, retry_after_ms)

    retry_blocked_by_idempotency = False
    if retryable and not is_idempotent:
        retryable = False
        retry_blocked_by_idempotency = True
        backoff_ms = 0
        max_retries = 0
        hints.append("Retry suppressed because is_idempotent is False.")

    backoff_schedule_ms = [backoff_ms * (2**step) for step in range(max_retries)] if retryable else []

    data_summary = None
    if isinstance(data, dict):
        data_summary = {"type": "object", "keys": sorted(str(k) for k in data.keys())}
    elif isinstance(data, list):
        data_summary = {"type": "array", "length": len(data)}
    elif data is not None:
        data_summary = {"type": type(data).__name__}

    return {
        "code": raw_code,
        "code_space": code_space,
        "canonical_name": canonical_name,
        "category": category,
        "severity": severity,
        "message": message,
        "retryable": retryable,
        "retry_blocked_by_idempotency": retry_blocked_by_idempotency,
        "backoff_ms": backoff_ms,
        "max_retries": max_retries,
        "backoff_schedule_ms": backoff_schedule_ms,
        "retry_after_ms": retry_after_ms,
        "inferred_from_message": inferred_override or raw_code not in STANDARD_ERRORS,
        "hints": hints,
        "envelope_id": envelope_id,
        "data_summary": data_summary,
    }


def _tool_normalize_error(args: dict[str, Any]) -> dict[str, Any]:
    err, envelope_id = _extract_error_obj(args)
    is_idempotent = bool(args.get("is_idempotent", True))
    return _normalize_record(err, envelope_id, is_idempotent)


def _tool_validate_error_envelope(args: dict[str, Any]) -> dict[str, Any]:
    envelope = args.get("envelope")
    if not isinstance(envelope, dict):
        raise ValueError("'envelope' must be a JSON object.")
    strict_codes = bool(args.get("strict_codes", False))

    issues: list[str] = []
    warnings: list[str] = []

    if envelope.get("jsonrpc") != "2.0":
        issues.append("Field 'jsonrpc' must be strictly '2.0'.")
    if "id" not in envelope:
        issues.append("Field 'id' is required on JSON-RPC 2.0 error responses (may be null for parse errors).")
    elif not _is_valid_jsonrpc_id(envelope.get("id")):
        issues.append("Field 'id' must be a string, integer (not boolean), or null.")

    if "result" in envelope and "error" in envelope:
        issues.append("Envelope must not contain both 'result' and 'error'.")
    if "error" not in envelope:
        issues.append("Missing required 'error' object.")
        return {
            "valid": False,
            "issues": issues,
            "warnings": warnings,
            "normalized": None,
        }

    err = envelope.get("error")
    if not isinstance(err, dict):
        issues.append("Field 'error' must be a JSON object.")
        return {
            "valid": False,
            "issues": issues,
            "warnings": warnings,
            "normalized": None,
        }

    code = err.get("code")
    if isinstance(code, bool) or not isinstance(code, int):
        issues.append("Field 'error.code' must be an integer.")
    else:
        if code == -32700 and envelope.get("id") is not None:
            warnings.append("Parse errors (-32700) typically set envelope 'id' to null.")
        if strict_codes and -32099 <= code <= -32000 and code not in STANDARD_ERRORS:
            warnings.append(f"Server-range code {code} is not in the built-in MCP map.")
        extra_keys = sorted(set(err.keys()) - {"code", "message", "data"})
        if extra_keys:
            warnings.append(f"Non-standard keys inside 'error' object: {', '.join(extra_keys)}.")

    message = err.get("message")
    if not isinstance(message, str) or not message.strip():
        issues.append("Field 'error.message' must be a non-empty string.")
    elif len(message) > 512:
        warnings.append("Field 'error.message' exceeds 512 chars; move verbose detail to 'error.data'.")

    normalized = None
    if isinstance(code, int) and not isinstance(code, bool):
        normalized = _normalize_record(err, envelope.get("id"), is_idempotent=True)

    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
        "normalized": normalized,
    }


def _tool_batch_classify_errors(args: dict[str, Any]) -> dict[str, Any]:
    items = args.get("errors")
    if not isinstance(items, list) or not items:
        raise ValueError("'errors' must be a non-empty array of error objects or envelopes.")
    is_idempotent = bool(args.get("is_idempotent", True))

    records: list[dict[str, Any]] = []
    invalid_entries: list[dict[str, Any]] = []
    code_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    severity_counts: Counter[str] = Counter()
    retryable_count = 0

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            invalid_entries.append({"index": idx, "reason": "Entry is not a JSON object."})
            continue
        try:
            err, env_id = _extract_error_obj({"error": item})
            rec = _normalize_record(err, env_id, is_idempotent)
        except ValueError as exc:
            invalid_entries.append({"index": idx, "reason": str(exc)})
            continue
        records.append(rec)
        code_counts[rec["canonical_name"]] += 1
        category_counts[rec["category"]] += 1
        severity_counts[rec["severity"]] += 1
        if rec["retryable"]:
            retryable_count += 1

    valid_total = len(records)
    retryable_ratio = round(retryable_count / valid_total, 4) if valid_total else 0.0
    dominant_category = category_counts.most_common(1)[0][0] if category_counts else "none"
    max_severity = (
        max(records, key=lambda r: _SEVERITY_RANK.get(r["severity"], 0))["severity"]
        if records
        else "none"
    )

    if valid_total >= 3 and retryable_ratio >= 0.7:
        storm_risk = "high"
        circuit_breaker = "open_short_circuit"
    elif retryable_ratio >= 0.4 and valid_total >= 2:
        storm_risk = "medium"
        circuit_breaker = "throttle_and_backoff"
    else:
        storm_risk = "low"
        circuit_breaker = "normal"

    seen_hints: list[str] = []
    for rec in sorted(records, key=lambda r: _SEVERITY_RANK.get(r["severity"], 0), reverse=True):
        if rec["hints"] and rec["hints"][0] not in seen_hints:
            seen_hints.append(rec["hints"][0])

    return {
        "total_input": len(items),
        "classified_count": valid_total,
        "invalid_count": len(invalid_entries),
        "invalid_entries": invalid_entries,
        "retryable_count": retryable_count,
        "non_retryable_count": valid_total - retryable_count,
        "retryable_ratio": retryable_ratio,
        "dominant_category": dominant_category,
        "max_severity": max_severity,
        "retry_storm_risk": storm_risk,
        "circuit_breaker_action": circuit_breaker,
        "by_canonical_name": dict(code_counts.most_common()),
        "by_category": dict(category_counts.most_common()),
        "by_severity": dict(severity_counts.most_common()),
        "priority_remediation": seen_hints[:5],
        "records": records,
    }


def _tool_list_error_codes(args: dict[str, Any]) -> dict[str, Any]:
    category_filter = str(args.get("category", "")).strip().lower()
    retryable_filter = args.get("retryable")
    query = str(args.get("query", "")).strip().lower()

    entries: list[dict[str, Any]] = []
    for code in sorted(STANDARD_ERRORS.keys()):
        meta = STANDARD_ERRORS[code]
        if category_filter and meta["category"].lower() != category_filter:
            continue
        if isinstance(retryable_filter, bool) and bool(meta["retryable"]) != retryable_filter:
            continue
        if query:
            haystack = f"{code} {meta['name']} {meta['category']} {meta['summary']}".lower()
            if query not in haystack:
                continue
        entries.append(
            {
                "code": code,
                "code_space": _classify_code_space(code),
                "name": meta["name"],
                "category": meta["category"],
                "severity": meta["severity"],
                "retryable": meta["retryable"],
                "backoff_ms": meta["backoff_ms"],
                "max_retries": meta["max_retries"],
                "summary": meta["summary"],
            }
        )

    return {"count": len(entries), "codes": entries}


_DISPATCH = {
    "normalize_error": _tool_normalize_error,
    "validate_error_envelope": _tool_validate_error_envelope,
    "batch_classify_errors": _tool_batch_classify_errors,
    "list_error_codes": _tool_list_error_codes,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="MCP Error Normalizer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
