"""Retry-After & Rate-Limit Header Parser (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-retry-hdr"


def _parse_now(now_utc: str | int | float | None) -> datetime:
    if now_utc is None:
        return datetime(2026, 10, 1, 12, 0, 0, tzinfo=timezone.utc)
    if isinstance(now_utc, (int, float)) and not isinstance(now_utc, bool):
        return datetime.fromtimestamp(float(now_utc), tz=timezone.utc)
    text = str(now_utc).strip()
    if text.lstrip("-").isdigit():
        return datetime.fromtimestamp(int(text), tz=timezone.utc)
    norm = text[:-1] + "+00:00" if text.endswith("Z") else text
    dt = datetime.fromisoformat(norm)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _lower_headers(headers: dict[str, Any]) -> dict[str, str]:
    if not isinstance(headers, dict):
        raise ValueError("headers must be an object.")
    return {str(k).strip().lower(): str(v).strip() for k, v in headers.items()}


def parse_retry_after(
    value: str | int | float,
    now_utc: str | int | float | None = None,
    max_wait_seconds: float = 3600.0,
) -> dict[str, Any]:
    """Parse an HTTP Retry-After header (delta-seconds or RFC 7231 HTTP-date)."""
    if max_wait_seconds < 0:
        raise ValueError("max_wait_seconds must be non-negative.")
    raw = str(value).strip()
    if not raw:
        raise ValueError("Retry-After value cannot be empty.")
    ref = _parse_now(now_utc)

    try:
        delay = float(raw)
        kind = "delta_seconds"
        if delay < 0:
            return {
                "valid": False,
                "kind": kind,
                "raw": raw,
                "error": "Negative Retry-After delta is invalid.",
                "wait_seconds": 0.0,
                "clamped": False,
            }
    except ValueError:
        try:
            target = parsedate_to_datetime(raw)
            if target.tzinfo is None:
                target = target.replace(tzinfo=timezone.utc)
            delay = max(0.0, (target.astimezone(timezone.utc) - ref).total_seconds())
            kind = "http_date"
        except (TypeError, ValueError):
            return {
                "valid": False,
                "kind": "unknown",
                "raw": raw,
                "error": "Unrecognized Retry-After format.",
                "wait_seconds": 0.0,
                "clamped": False,
            }

    clamped = delay > max_wait_seconds
    wait_seconds = round(min(delay, max_wait_seconds), 3)
    return {
        "valid": True,
        "kind": kind,
        "raw": raw,
        "reference_utc": ref.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "raw_wait_seconds": round(delay, 3),
        "wait_seconds": wait_seconds,
        "clamped": clamped,
    }


def _extract_reset_seconds(raw_reset: str | None, ref: datetime) -> tuple[float | None, str | None]:
    if raw_reset is None or not raw_reset.strip():
        return None, None
    token = raw_reset.strip()
    try:
        num = float(token)
    except ValueError:
        return None, "unparseable_reset"
    if num >= 1_000_000_000:
        return round(max(0.0, num - ref.timestamp()), 3), "epoch_timestamp"
    return round(max(0.0, num), 3), "delta_seconds"


def parse_ratelimit_headers(
    headers: dict[str, Any],
    now_utc: str | int | float | None = None,
) -> dict[str, Any]:
    """Normalize standard RateLimit-* and legacy X-RateLimit-* HTTP headers."""
    hdrs = _lower_headers(headers)
    ref = _parse_now(now_utc)

    standard_used = any(k in hdrs for k in ("ratelimit-limit", "ratelimit-remaining", "ratelimit-reset", "ratelimit-policy"))
    limit_raw = hdrs.get("ratelimit-limit") or hdrs.get("x-ratelimit-limit")
    rem_raw = hdrs.get("ratelimit-remaining") or hdrs.get("x-ratelimit-remaining")
    reset_raw = hdrs.get("ratelimit-reset") or hdrs.get("x-ratelimit-reset")
    retry_raw = hdrs.get("retry-after")
    policy_raw = hdrs.get("ratelimit-policy")

    limit_val = int(float(limit_raw)) if limit_raw is not None else None
    rem_val = int(float(rem_raw)) if rem_raw is not None else None
    reset_sec, reset_kind = _extract_reset_seconds(reset_raw, ref)
    retry_info = parse_retry_after(retry_raw, now_utc=ref.timestamp()) if retry_raw is not None else None

    if rem_val is not None and rem_val <= 0:
        state = "exhausted"
    elif retry_info and retry_info["valid"] and retry_info["wait_seconds"] > 0:
        state = "throttled"
    elif limit_val and rem_val is not None and (rem_val / limit_val) <= 0.15:
        state = "low_quota"
    else:
        state = "healthy"

    return {
        "style": "ietf_standard" if standard_used else "legacy_x_prefix",
        "limit": limit_val,
        "remaining": rem_val,
        "reset_seconds": reset_sec,
        "reset_kind": reset_kind,
        "policy": policy_raw,
        "retry_after": retry_info,
        "quota_state": state,
    }


def plan_retry_schedule(
    headers: dict[str, Any],
    max_attempts: int = 5,
    base_delay_seconds: float = 2.0,
    max_delay_seconds: float = 300.0,
    jitter_ratio: float = 0.0,
    now_utc: str | int | float | None = None,
) -> dict[str, Any]:
    """Build a bounded retry backoff schedule honoring Retry-After and RateLimit headers."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1.")
    if base_delay_seconds <= 0 or max_delay_seconds <= 0:
        raise ValueError("Delay bounds must be positive.")
    if not (0.0 <= jitter_ratio <= 0.5):
        raise ValueError("jitter_ratio must be in [0.0, 0.5].")

    parsed = parse_ratelimit_headers(headers, now_utc=now_utc)
    floor_wait = 0.0
    if parsed["retry_after"] and parsed["retry_after"]["valid"]:
        floor_wait = max(floor_wait, parsed["retry_after"]["wait_seconds"])
    if parsed["quota_state"] == "exhausted" and parsed["reset_seconds"] is not None:
        floor_wait = max(floor_wait, parsed["reset_seconds"])

    schedule: list[dict[str, Any]] = []
    cumulative = 0.0
    for attempt in range(1, max_attempts + 1):
        exp_delay = min(max_delay_seconds, base_delay_seconds * (2 ** (attempt - 1)))
        wait = exp_delay if attempt > 1 else max(floor_wait, exp_delay if floor_wait == 0 else floor_wait)
        wait = min(max_delay_seconds, wait)
        low = round(wait * (1.0 - jitter_ratio), 3)
        high = round(min(max_delay_seconds, wait * (1.0 + jitter_ratio)), 3)
        cumulative += wait
        schedule.append(
            {
                "attempt": attempt,
                "wait_seconds": round(wait, 3),
                "jitter_min_seconds": low,
                "jitter_max_seconds": high,
                "cumulative_seconds": round(cumulative, 3),
                "source": "header_floor" if (attempt == 1 and floor_wait > 0) else "exponential_backoff",
            }
        )

    return {
        "quota_state": parsed["quota_state"],
        "header_floor_seconds": round(floor_wait, 3),
        "total_window_seconds": round(cumulative, 3),
        "schedule": schedule,
    }


def compute_burst_budget(
    headers: dict[str, Any],
    safety_margin: float = 0.85,
    now_utc: str | int | float | None = None,
) -> dict[str, Any]:
    """Derive a sustainable pacing rate and safe immediate burst count from headers."""
    if not (0.1 <= safety_margin <= 1.0):
        raise ValueError("safety_margin must be in [0.1, 1.0].")
    parsed = parse_ratelimit_headers(headers, now_utc=now_utc)
    rem = parsed["remaining"]
    limit = parsed["limit"]
    reset_s = parsed["reset_seconds"]

    if rem is None or reset_s is None:
        return {
            "computable": False,
            "quota_state": parsed["quota_state"],
            "safe_burst": 0,
            "sustainable_rps": None,
            "recommended_interval_ms": None,
            "note": "Both remaining and reset headers are required to compute burst budget.",
        }

    safe_burst = max(0, int(rem * safety_margin))
    if reset_s <= 0:
        rps = float(safe_burst) if safe_burst > 0 else 0.0
    else:
        rps = round(safe_burst / reset_s, 4)
    interval_ms = round(1000.0 / rps, 2) if rps > 0 else None
    refill_rps = round((limit * safety_margin) / max(1.0, reset_s), 4) if limit else None

    return {
        "computable": True,
        "quota_state": parsed["quota_state"],
        "safety_margin": safety_margin,
        "remaining": rem,
        "reset_seconds": reset_s,
        "safe_burst": safe_burst,
        "sustainable_rps": rps,
        "refill_rps_estimate": refill_rps,
        "recommended_interval_ms": interval_ms,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_retry_after",
        "description": "Parse an HTTP Retry-After header (delta-seconds or RFC 7231 HTTP-date).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": ["string", "number"]},
                "now_utc": {"type": ["string", "number"]},
                "max_wait_seconds": {"type": "number", "default": 3600.0},
            },
            "required": ["value"],
        },
    },
    {
        "name": "parse_ratelimit_headers",
        "description": "Normalize IETF RateLimit-* and legacy X-RateLimit-* headers into quota state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "object"},
                "now_utc": {"type": ["string", "number"]},
            },
            "required": ["headers"],
        },
    },
    {
        "name": "plan_retry_schedule",
        "description": "Generate a bounded retry backoff schedule honoring Retry-After and reset headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "object"},
                "max_attempts": {"type": "integer", "default": 5},
                "base_delay_seconds": {"type": "number", "default": 2.0},
                "max_delay_seconds": {"type": "number", "default": 300.0},
                "jitter_ratio": {"type": "number", "default": 0.0},
                "now_utc": {"type": ["string", "number"]},
            },
            "required": ["headers"],
        },
    },
    {
        "name": "compute_burst_budget",
        "description": "Compute safe burst count and sustainable pacing rate from rate-limit response headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "object"},
                "safety_margin": {"type": "number", "default": 0.85},
                "now_utc": {"type": ["string", "number"]},
            },
            "required": ["headers"],
        },
    },
]

TOOL_HANDLERS = {
    "parse_retry_after": parse_retry_after,
    "parse_ratelimit_headers": parse_ratelimit_headers,
    "plan_retry_schedule": plan_retry_schedule,
    "compute_burst_budget": compute_burst_budget,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retry-After & Rate-Limit Header Parser CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
