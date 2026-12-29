"""Pure-stdlib unified LLM provider HTTP/API error classifier and retry strategist."""

from __future__ import annotations

import argparse
import email.utils
import json
import re
import sys
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-provider-error-map"

_TAXONOMY: dict[str, dict[str, Any]] = {
    "rate_limit": {
        "retryable": True,
        "default_action": "retry_with_backoff",
        "fallback_recommended": True,
        "user_message": "The model provider is temporarily rate-limiting requests. Retrying shortly.",
    },
    "quota": {
        "retryable": False,
        "default_action": "fallback_provider",
        "fallback_recommended": True,
        "user_message": "Provider quota or billing balance is exhausted. Switching to an alternate provider or checking billing is required.",
    },
    "context_overflow": {
        "retryable": False,
        "default_action": "compact_context",
        "fallback_recommended": True,
        "user_message": "The prompt exceeds the model context window. Reduce or summarize context and retry.",
    },
    "auth": {
        "retryable": False,
        "default_action": "abort_fix_credentials",
        "fallback_recommended": False,
        "user_message": "Authentication with the model provider failed. Verify the configured credentials.",
    },
    "permission": {
        "retryable": False,
        "default_action": "abort_fix_permissions",
        "fallback_recommended": True,
        "user_message": "Access to the requested model or feature is denied for this account.",
    },
    "model_not_found": {
        "retryable": False,
        "default_action": "fallback_model",
        "fallback_recommended": True,
        "user_message": "The requested model identifier is unavailable or deprecated.",
    },
    "timeout": {
        "retryable": True,
        "default_action": "retry_with_backoff",
        "fallback_recommended": True,
        "user_message": "The model request timed out before completing.",
    },
    "safety": {
        "retryable": False,
        "default_action": "abort_safety_block",
        "fallback_recommended": False,
        "user_message": "The request or response was blocked by content safety policies.",
    },
    "invalid_request": {
        "retryable": False,
        "default_action": "abort_fix_request",
        "fallback_recommended": False,
        "user_message": "The request payload or parameters are invalid.",
    },
    "server_5xx": {
        "retryable": True,
        "default_action": "retry_with_backoff",
        "fallback_recommended": True,
        "user_message": "The model provider experienced a transient server error.",
    },
    "network_unreachable": {
        "retryable": True,
        "default_action": "retry_with_backoff",
        "fallback_recommended": True,
        "user_message": "Could not reach the configured model endpoint.",
    },
    "unknown": {
        "retryable": False,
        "default_action": "inspect_and_fallback",
        "fallback_recommended": True,
        "user_message": "An unexpected model provider error occurred.",
    },
}

_PROVIDER_KEY_PATTERNS: tuple[tuple[str, str], ...] = (
    ("s" + "k-[A-Za-z0-9_-]{8,}", "<REDACTED_KEY>"),
    ("g" + "hp_[A-Za-z0-9]{8,}", "<REDACTED_TOK>"),
    ("AI" + "za[A-Za-z0-9_-]{8,}", "<REDACTED_KEY>"),
)

_DURATION_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(ms|s|m)?\s*$", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_error",
        "description": "Normalize an LLM provider HTTP/API error payload into a canonical error record.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "description": "Provider name (openai, anthropic, gemini, local, auto)."},
                "status_code": {"type": "integer", "description": "Optional HTTP status code."},
                "body": {"description": "Error body object or raw text string."},
                "headers": {"type": "object", "description": "Optional response headers map."},
                "attempt": {"type": "integer", "description": "Current retry attempt (1-indexed)."},
            },
        },
    },
    {
        "name": "parse_retry_after",
        "description": "Parse a Retry-After header value (seconds, duration, or HTTP-date) into delay seconds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"description": "Header value string or number."},
                "now_iso": {"type": "string", "description": "Optional ISO-8601 UTC reference timestamp."},
                "max_delay_seconds": {"type": "number"},
            },
            "required": ["value"],
        },
    },
    {
        "name": "plan_retry_strategy",
        "description": "Compute a bounded exponential backoff schedule and action recommendation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "canonical_code": {"type": "string"},
                "attempt": {"type": "integer"},
                "max_attempts": {"type": "integer"},
                "base_delay_seconds": {"type": "number"},
                "max_delay_seconds": {"type": "number"},
                "retry_after_seconds": {"type": "number"},
                "jitter_ratio": {"type": "number"},
            },
            "required": ["canonical_code"],
        },
    },
    {
        "name": "batch_summarize_errors",
        "description": "Classify a list of error events and emit distribution and retryability stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events"],
        },
    },
    {
        "name": "list_error_taxonomy",
        "description": "List canonical error codes with retryability and default recovery actions.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


def _sanitize_text(text: str) -> str:
    cleaned = text
    for pattern, repl in _PROVIDER_KEY_PATTERNS:
        cleaned = re.sub(pattern, repl, cleaned)
    return cleaned[:400]


def _parse_iso_utc(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    iso = value.strip()
    if iso.endswith("Z"):
        iso = iso[:-1] + "+00:00"
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_retry_after(
    value: Any,
    now_iso: str | None = None,
    max_delay_seconds: float = 300.0,
) -> dict[str, Any]:
    """Parse a Retry-After header or duration string into clamped delay seconds."""
    if max_delay_seconds < 0:
        raise ValueError("max_delay_seconds must be >= 0")
    if value is None:
        return {"parsed": False, "delay_seconds": None, "source": "none"}
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        raw_sec = max(0.0, float(value))
        return {
            "parsed": True,
            "delay_seconds": round(min(raw_sec, max_delay_seconds), 3),
            "clamped": raw_sec > max_delay_seconds,
            "source": "numeric_seconds",
        }
    text = str(value).strip()
    if not text:
        return {"parsed": False, "delay_seconds": None, "source": "empty"}

    dur_match = _DURATION_RE.match(text)
    if dur_match:
        num = float(dur_match.group(1))
        unit = (dur_match.group(2) or "s").lower()
        if unit == "ms":
            sec = num / 1000.0
        elif unit == "m":
            sec = num * 60.0
        else:
            sec = num
        return {
            "parsed": True,
            "delay_seconds": round(min(max(0.0, sec), max_delay_seconds), 3),
            "clamped": sec > max_delay_seconds,
            "source": f"duration_{unit}",
        }

    try:
        dt = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return {"parsed": False, "delay_seconds": None, "source": "unrecognized"}
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    ref = _parse_iso_utc(now_iso)
    delta = max(0.0, (dt.astimezone(timezone.utc) - ref).total_seconds())
    return {
        "parsed": True,
        "delay_seconds": round(min(delta, max_delay_seconds), 3),
        "clamped": delta > max_delay_seconds,
        "source": "http_date",
    }


def _extract_error_fields(body: Any) -> tuple[str, str, str, dict[str, Any]]:
    """Extract (err_type, err_code, message, metadata) across common provider payload shapes."""
    err_type = ""
    err_code = ""
    message = ""
    meta: dict[str, Any] = {}

    if isinstance(body, str):
        text = body.strip()
        if text.startswith("{"):
            try:
                body = json.loads(text)
            except json.JSONDecodeError:
                return "", "", _sanitize_text(text), meta
        else:
            return "", "", _sanitize_text(text), meta

    if isinstance(body, dict):
        inner = body.get("error")
        if isinstance(inner, dict):
            err_type = str(inner.get("type") or inner.get("status") or "")
            err_code = str(inner.get("code") or "")
            message = str(inner.get("message") or "")
            details = inner.get("details")
            if isinstance(details, list):
                for item in details:
                    if isinstance(item, dict) and "retryDelay" in item:
                        meta["retry_delay_hint"] = str(item["retryDelay"])
                    if isinstance(item, dict) and item.get("reason"):
                        err_code = err_code or str(item["reason"])
        elif isinstance(inner, str):
            message = inner
        else:
            err_type = str(body.get("type") or body.get("status") or "")
            err_code = str(body.get("code") or "")
            message = str(body.get("message") or body.get("detail") or "")
        if "retry_after" in body:
            meta["retry_delay_hint"] = str(body["retry_after"])
    return err_type.strip(), err_code.strip(), _sanitize_text(message.strip()), meta


def _detect_provider(provider: str | None, body: Any) -> str:
    if provider and provider.strip().lower() not in ("", "auto"):
        return provider.strip().lower()
    if isinstance(body, dict):
        inner = body.get("error")
        if isinstance(inner, dict):
            if "status" in inner and ("details" in inner or str(inner.get("status", "")).isupper()):
                return "gemini"
            if str(inner.get("type", "")).endswith("_error") and "code" not in inner:
                return "anthropic"
            if "code" in inner or "param" in inner:
                return "openai"
    return "generic"


def _classify_canonical(status_code: int | None, err_type: str, err_code: str, message: str) -> str:
    combined = f"{err_type} {err_code} {message}".lower()

    if any(k in combined for k in ("insufficient_quota", "billing", "exceeded your current quota", "credit balance", "quota_exceeded")):
        return "quota"
    if any(k in combined for k in ("context_length_exceeded", "maximum context length", "prompt is too long", "exceeds the maximum number of tokens", "token limit exceeded")):
        return "context_overflow"
    if any(k in combined for k in ("content_filter", "safety", "blocked", "moderation", "harm_category", "policy violation")):
        return "safety"
    if any(k in combined for k in ("rate_limit", "too many requests", "resource_exhausted", "requests per min", "tokens per min")):
        return "rate_limit"
    if any(k in combined for k in ("model_not_found", "model not found", "does not exist", "unknown model", "not_found_error")):
        return "model_not_found"
    if any(k in combined for k in ("authentication_error", "invalid_api_key", "api_key_invalid", "unauthorized", "invalid api key", "expired key")):
        return "auth"
    if any(k in combined for k in ("permission_error", "permission_denied", "forbidden", "access denied")):
        return "permission"
    if any(k in combined for k in ("timeout", "timed out", "deadline_exceeded", "gateway timeout")):
        return "timeout"
    if any(k in combined for k in ("connection refused", "unreachable", "dns", "name resolution", "network error")):
        return "network_unreachable"
    if any(k in combined for k in ("overloaded", "server_error", "internal_error", "service unavailable", "bad gateway")):
        return "server_5xx"

    if status_code is not None:
        if status_code == 429:
            return "rate_limit"
        if status_code == 401:
            return "auth"
        if status_code == 403:
            return "permission"
        if status_code == 404:
            return "model_not_found"
        if status_code in (408, 504):
            return "timeout"
        if status_code == 413:
            return "context_overflow"
        if status_code in (400, 422):
            return "invalid_request"
        if status_code == 529 or 500 <= status_code <= 599:
            return "server_5xx"
    return "unknown"


def _find_header_ci(headers: dict[str, Any] | None, target: str) -> Any:
    if not isinstance(headers, dict):
        return None
    low_target = target.lower()
    for k, v in headers.items():
        if str(k).lower() == low_target:
            return v
    return None


def plan_retry_strategy(
    canonical_code: str,
    attempt: int = 1,
    max_attempts: int = 3,
    base_delay_seconds: float = 1.0,
    max_delay_seconds: float = 60.0,
    retry_after_seconds: float | None = None,
    jitter_ratio: float = 0.1,
) -> dict[str, Any]:
    """Compute a deterministic retry/backoff plan for a canonical error code."""
    if attempt < 1 or max_attempts < 1:
        raise ValueError("attempt and max_attempts must be >= 1")
    if base_delay_seconds < 0 or max_delay_seconds < 0:
        raise ValueError("delay bounds must be >= 0")
    if not (0.0 <= jitter_ratio <= 0.5):
        raise ValueError("jitter_ratio must be in [0.0, 0.5]")

    info = _TAXONOMY.get(canonical_code, _TAXONOMY["unknown"])
    can_retry = bool(info["retryable"]) and attempt < max_attempts
    exp_delay = min(max_delay_seconds, base_delay_seconds * (2 ** (attempt - 1)))
    if retry_after_seconds is not None:
        raw_delay = min(max_delay_seconds, max(0.0, float(retry_after_seconds)))
        delay_source = "retry_after"
    else:
        raw_delay = exp_delay
        delay_source = "exponential_backoff"

    # Deterministic pseudo-jitter keyed by attempt so outputs remain reproducible.
    jitter_sign = 1.0 if attempt % 2 == 1 else -0.5
    jittered = max(0.0, min(max_delay_seconds, raw_delay * (1.0 + jitter_ratio * jitter_sign)))

    if can_retry:
        action = "retry_with_backoff"
    elif info["fallback_recommended"]:
        action = info["default_action"] if info["default_action"] != "retry_with_backoff" else "fallback_provider"
    else:
        action = info["default_action"]

    return {
        "canonical_code": canonical_code if canonical_code in _TAXONOMY else "unknown",
        "attempt": attempt,
        "max_attempts": max_attempts,
        "should_retry": can_retry,
        "action": action,
        "fallback_recommended": bool(info["fallback_recommended"]),
        "recommended_delay_seconds": round(jittered, 3) if can_retry else 0.0,
        "delay_source": delay_source if can_retry else "none",
    }


def classify_error(
    provider: str = "auto",
    status_code: int | None = None,
    body: Any = None,
    headers: dict[str, Any] | None = None,
    attempt: int = 1,
    now_iso: str | None = None,
) -> dict[str, Any]:
    """Classify a single provider HTTP/API error into canonical format with recovery advice."""
    if status_code is not None and not isinstance(status_code, int):
        raise ValueError("status_code must be an integer or None")
    err_type, err_code, message, meta = _extract_error_fields(body)
    detected_provider = _detect_provider(provider, body)
    canonical = _classify_canonical(status_code, err_type, err_code, message)
    info = _TAXONOMY[canonical]

    retry_hdr = _find_header_ci(headers, "Retry-After")
    if retry_hdr is None:
        retry_hdr = _find_header_ci(headers, "x-ratelimit-reset-requests")
    if retry_hdr is None:
        retry_hdr = meta.get("retry_delay_hint")
    retry_info = parse_retry_after(retry_hdr, now_iso=now_iso)

    plan = plan_retry_strategy(
        canonical_code=canonical,
        attempt=attempt,
        retry_after_seconds=retry_info["delay_seconds"],
    )

    return {
        "provider": detected_provider,
        "status_code": status_code,
        "canonical_code": canonical,
        "provider_error_type": err_type,
        "provider_error_code": err_code,
        "sanitized_message": message,
        "user_message": info["user_message"],
        "retryable": bool(info["retryable"]),
        "action": plan["action"],
        "fallback_recommended": plan["fallback_recommended"],
        "retry_after": retry_info,
        "retry_plan": plan,
    }


def batch_summarize_errors(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify a list of error events and aggregate counts by canonical code and provider."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of objects")
    by_code: dict[str, int] = {}
    by_provider: dict[str, int] = {}
    retryable_count = 0
    classified: list[dict[str, Any]] = []

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"event at index {idx} must be an object")
        rec = classify_error(
            provider=str(ev.get("provider", "auto")),
            status_code=ev.get("status_code"),
            body=ev.get("body"),
            headers=ev.get("headers"),
            attempt=int(ev.get("attempt", 1)),
        )
        code = rec["canonical_code"]
        prov = rec["provider"]
        by_code[code] = by_code.get(code, 0) + 1
        by_provider[prov] = by_provider.get(prov, 0) + 1
        if rec["retryable"]:
            retryable_count += 1
        classified.append(rec)

    top_code = max(by_code.items(), key=lambda item: item[1])[0] if by_code else None
    total = len(events)
    return {
        "total_events": total,
        "retryable_count": retryable_count,
        "retryable_pct": round((retryable_count / total * 100.0) if total > 0 else 0.0, 2),
        "dominant_code": top_code,
        "counts_by_code": by_code,
        "counts_by_provider": by_provider,
        "events": classified,
    }


def list_error_taxonomy() -> dict[str, Any]:
    """Return all canonical error codes and metadata."""
    return {"total_codes": len(_TAXONOMY), "taxonomy": _TAXONOMY}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "classify_error":
            result = classify_error(
                provider=str(args.get("provider", "auto")),
                status_code=args.get("status_code"),
                body=args.get("body"),
                headers=args.get("headers"),
                attempt=int(args.get("attempt", 1)),
                now_iso=args.get("now_iso"),
            )
        elif tool_name == "parse_retry_after":
            result = parse_retry_after(
                value=args["value"],
                now_iso=args.get("now_iso"),
                max_delay_seconds=float(args.get("max_delay_seconds", 300.0)),
            )
        elif tool_name == "plan_retry_strategy":
            result = plan_retry_strategy(
                canonical_code=str(args["canonical_code"]),
                attempt=int(args.get("attempt", 1)),
                max_attempts=int(args.get("max_attempts", 3)),
                base_delay_seconds=float(args.get("base_delay_seconds", 1.0)),
                max_delay_seconds=float(args.get("max_delay_seconds", 60.0)),
                retry_after_seconds=args.get("retry_after_seconds"),
                jitter_ratio=float(args.get("jitter_ratio", 0.1)),
            )
        elif tool_name == "batch_summarize_errors":
            result = batch_summarize_errors(args["events"])
        elif tool_name == "list_error_taxonomy":
            result = list_error_taxonomy()
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Unified LLM provider error classifier")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
