"""Webhook Delivery & Retry Backoff Simulator (superai-webhook-retry-sim).

Pure Python 3.12 standard-library simulator covering exponential backoff with
jitter, DLQ and circuit-breaker threshold planning, idempotency-key TTL
deduplication windows, and delivery SLA attainment estimation.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import random
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-retry-sim"
DEFAULT_ENDPOINT_URL = "https://hooks.example.org/webhook/events"
JITTER_MODES = ("none", "full", "equal", "decorrelated")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_retry_schedule",
        "description": "Simulate exponential backoff retry delays with configurable jitter mode and deterministic seed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoint_url": {"type": "string", "default": DEFAULT_ENDPOINT_URL},
                "base_delay_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 2.0},
                "multiplier": {"type": "number", "minimum": 1.0, "default": 2.0},
                "max_delay_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 300.0},
                "max_attempts": {"type": "integer", "minimum": 1, "maximum": 30, "default": 6},
                "jitter": {"type": "string", "enum": list(JITTER_MODES), "default": "full"},
                "seed": {"type": "integer", "default": 42},
                "timeout_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 5.0},
            },
        },
    },
    {
        "name": "plan_dlq_thresholds",
        "description": "Compute DLQ routing policy, circuit-breaker thresholds, and replay cadence from webhook delivery stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events_per_minute": {"type": "number", "minimum": 0, "default": 120.0},
                "failure_rate_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 5.0},
                "poison_rate_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 0.5},
                "max_attempts": {"type": "integer", "minimum": 1, "default": 6},
                "dlq_retention_hours": {"type": "integer", "minimum": 1, "default": 72},
                "tier": {"type": "string", "enum": ["critical", "standard", "best_effort"], "default": "standard"},
            },
        },
    },
    {
        "name": "simulate_idempotency_window",
        "description": "Simulate idempotency-key TTL deduplication over a stream of timestamped webhook deliveries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "idempotency_key": {"type": "string"},
                            "timestamp": {"type": "string"},
                            "event_type": {"type": "string"},
                        },
                        "required": ["idempotency_key", "timestamp"],
                    },
                },
                "ttl_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 3600.0},
                "bytes_per_key": {"type": "integer", "minimum": 16, "default": 128},
            },
            "required": ["events"],
        },
    },
    {
        "name": "estimate_delivery_sla",
        "description": "Estimate eventual webhook delivery success rate, expected attempts, and SLA window compliance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "single_attempt_success_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 85.0},
                "base_delay_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 2.0},
                "multiplier": {"type": "number", "minimum": 1.0, "default": 2.0},
                "max_delay_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 300.0},
                "max_attempts": {"type": "integer", "minimum": 1, "maximum": 30, "default": 6},
                "jitter": {"type": "string", "enum": list(JITTER_MODES), "default": "full"},
                "sla_window_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 180.0},
                "target_delivery_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 99.5},
                "attempt_latency_seconds": {"type": "number", "minimum": 0, "default": 1.2},
            },
        },
    },
]


def _validate_endpoint(url: str) -> str:
    cleaned = str(url or "").strip()
    lowered = cleaned.lower()
    if not (lowered.startswith("https://") or lowered.startswith("http://")):
        raise ValueError(f"Unsupported endpoint_url scheme: {url!r}; only https:// or http:// allowed")
    return cleaned


def _parse_iso_utc(raw: str, field_name: str = "timestamp") -> datetime:
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 string")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 {field_name}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _compute_delay(
    attempt_index: int,
    base: float,
    multiplier: float,
    cap: float,
    jitter: str,
    prev_delay: float,
    rng: random.Random,
) -> tuple[float, float]:
    raw_cap = min(cap, base * (multiplier ** attempt_index))
    if jitter == "none":
        delay = raw_cap
    elif jitter == "full":
        delay = rng.uniform(0.0, raw_cap)
    elif jitter == "equal":
        half = raw_cap / 2.0
        delay = half + rng.uniform(0.0, half)
    elif jitter == "decorrelated":
        upper = max(base, prev_delay * 3.0)
        delay = min(cap, rng.uniform(base, upper))
    else:
        raise ValueError(f"Unsupported jitter mode: {jitter!r}")
    return round(raw_cap, 3), round(delay, 3)


def simulate_retry_schedule(
    endpoint_url: str = DEFAULT_ENDPOINT_URL,
    base_delay_seconds: float = 2.0,
    multiplier: float = 2.0,
    max_delay_seconds: float = 300.0,
    max_attempts: int = 6,
    jitter: str = "full",
    seed: int = 42,
    timeout_seconds: float = 5.0,
) -> dict[str, Any]:
    """Simulate an exponential backoff retry schedule with deterministic jitter."""
    endpoint = _validate_endpoint(endpoint_url)
    base = float(base_delay_seconds)
    mult = float(multiplier)
    cap = float(max_delay_seconds)
    attempts = int(max_attempts)
    timeout = float(timeout_seconds)
    jitter_key = str(jitter).strip().lower()

    if base <= 0 or cap <= 0 or timeout <= 0:
        raise ValueError("base_delay_seconds, max_delay_seconds, and timeout_seconds must be positive")
    if mult < 1.0:
        raise ValueError("multiplier must be >= 1.0")
    if attempts < 1 or attempts > 30:
        raise ValueError("max_attempts must be between 1 and 30")
    if jitter_key not in JITTER_MODES:
        raise ValueError(f"Unsupported jitter mode: {jitter!r}. Expected one of {JITTER_MODES}")

    rng = random.Random(int(seed))
    schedule: list[dict[str, Any]] = []
    cumulative = 0.0
    prev_delay = base

    for attempt in range(1, attempts + 1):
        if attempt == 1:
            raw_cap = 0.0
            wait_sec = 0.0
        else:
            raw_cap, wait_sec = _compute_delay(attempt - 2, base, mult, cap, jitter_key, prev_delay, rng)
            prev_delay = wait_sec
            cumulative += wait_sec
        schedule.append(
            {
                "attempt": attempt,
                "nominal_backoff_seconds": raw_cap,
                "actual_wait_seconds": wait_sec,
                "cumulative_wait_seconds": round(cumulative, 3),
                "timeout_seconds": timeout,
                "worst_case_elapsed_seconds": round(cumulative + attempt * timeout, 3),
            }
        )

    fingerprint = hashlib.sha256(f"{endpoint}|{base}|{mult}|{cap}|{attempts}|{jitter_key}|{seed}".encode("utf-8")).hexdigest()[:10]
    return {
        "simulation_id": f"sim-{fingerprint}",
        "endpoint_url": endpoint,
        "jitter": jitter_key,
        "seed": int(seed),
        "max_attempts": attempts,
        "total_wait_seconds": round(cumulative, 3),
        "worst_case_elapsed_seconds": schedule[-1]["worst_case_elapsed_seconds"],
        "schedule": schedule,
    }


def plan_dlq_thresholds(
    events_per_minute: float = 120.0,
    failure_rate_pct: float = 5.0,
    poison_rate_pct: float = 0.5,
    max_attempts: int = 6,
    dlq_retention_hours: int = 72,
    tier: str = "standard",
) -> dict[str, Any]:
    """Recommend DLQ thresholds, circuit-breaker rules, and replay sizing."""
    epm = float(events_per_minute)
    fail_pct = float(failure_rate_pct)
    poison_pct = float(poison_rate_pct)
    attempts = int(max_attempts)
    retention = int(dlq_retention_hours)
    tier_key = str(tier).strip().lower()

    if epm < 0 or fail_pct < 0 or fail_pct > 100 or poison_pct < 0 or poison_pct > 100:
        raise ValueError("rates must be non-negative and percentages within 0..100")
    if attempts < 1 or retention < 1:
        raise ValueError("max_attempts and dlq_retention_hours must be >= 1")
    if tier_key not in {"critical", "standard", "best_effort"}:
        raise ValueError(f"Unsupported tier: {tier!r}")

    p_fail = fail_pct / 100.0
    p_poison = poison_pct / 100.0
    transient_exhaust_rate = (p_fail ** attempts) if p_fail > 0 else 0.0
    dlq_rate = min(1.0, p_poison + (1.0 - p_poison) * transient_exhaust_rate)
    dlq_per_hour = round(epm * 60.0 * dlq_rate, 2)
    dlq_retention_peak = round(dlq_per_hour * retention, 1)

    tier_cfg = {
        "critical": {"cb_fail_pct": 10.0, "cb_min_calls": 20, "open_seconds": 30, "page_depth": 10},
        "standard": {"cb_fail_pct": 25.0, "cb_min_calls": 40, "open_seconds": 60, "page_depth": 50},
        "best_effort": {"cb_fail_pct": 45.0, "cb_min_calls": 60, "open_seconds": 120, "page_depth": 250},
    }[tier_key]

    retry_amplification = round(sum(p_fail ** k for k in range(attempts)), 3)
    peak_outbound_epm = round(epm * retry_amplification, 2)

    actions: list[str] = []
    if p_poison >= 0.02:
        actions.append("route HTTP 400/422 payload errors straight to DLQ without retry")
    if retry_amplification >= 1.25:
        actions.append("enable per-tenant rate limiter to absorb retry storm amplification")
    if dlq_per_hour >= tier_cfg["page_depth"]:
        actions.append("configure pager escalation on DLQ ingestion spike")
    if not actions:
        actions.append("default DLQ routing and daily automated inspection are sufficient")

    return {
        "tier": tier_key,
        "retry_amplification_factor": retry_amplification,
        "peak_outbound_epm": peak_outbound_epm,
        "estimated_dlq_rate_pct": round(dlq_rate * 100.0, 4),
        "estimated_dlq_events_per_hour": dlq_per_hour,
        "projected_dlq_retention_events": dlq_retention_peak,
        "circuit_breaker": {
            "open_on_failure_rate_pct": tier_cfg["cb_fail_pct"],
            "minimum_sample_window": tier_cfg["cb_min_calls"],
            "half_open_after_seconds": tier_cfg["open_seconds"],
        },
        "dlq_alert_threshold_events": tier_cfg["page_depth"],
        "dlq_retention_hours": retention,
        "recommended_replay_batch_size": max(10, min(500, int(max(10, dlq_per_hour // 4)))),
        "recommendations": actions,
    }


def simulate_idempotency_window(
    events: list[dict[str, Any]],
    ttl_seconds: float = 3600.0,
    bytes_per_key: int = 128,
) -> dict[str, Any]:
    """Simulate idempotency-key deduplication over timestamped deliveries."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    ttl = float(ttl_seconds)
    bpk = int(bytes_per_key)
    if ttl <= 0:
        raise ValueError("ttl_seconds must be positive")
    if bpk < 16:
        raise ValueError("bytes_per_key must be >= 16")

    parsed: list[tuple[datetime, int, str, str]] = []
    for idx, item in enumerate(events):
        if not isinstance(item, dict):
            raise ValueError(f"events[{idx}] must be an object")
        key = str(item.get("idempotency_key", "")).strip()
        if not key:
            raise ValueError(f"events[{idx}].idempotency_key must be non-empty")
        dt = _parse_iso_utc(item.get("timestamp", ""), f"events[{idx}].timestamp")
        ev_type = str(item.get("event_type", "generic")).strip() or "generic"
        parsed.append((dt, idx, key, ev_type))

    parsed.sort(key=lambda row: (row[0], row[1]))

    seen: dict[str, datetime] = {}
    accepted = 0
    duplicates_suppressed = 0
    expired_replays = 0
    peak_active_keys = 0
    decisions: list[dict[str, Any]] = []

    for dt, _idx, key, ev_type in parsed:
        expired_keys = [k for k, seen_dt in seen.items() if (dt - seen_dt).total_seconds() > ttl]
        for ek in expired_keys:
            del seen[ek]

        if key in seen:
            age = round((dt - seen[key]).total_seconds(), 2)
            duplicates_suppressed += 1
            status = "duplicate_suppressed"
        else:
            status = "accepted"
            accepted += 1
            age = 0.0
            if any(row[2] == key and row[0] < dt and (dt - row[0]).total_seconds() > ttl for row in parsed):
                expired_replays += 1
                status = "accepted_after_expiry"
            seen[key] = dt

        if len(seen) > peak_active_keys:
            peak_active_keys = len(seen)

        decisions.append(
            {
                "idempotency_key": key,
                "event_type": ev_type,
                "timestamp": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "decision": status,
                "key_age_seconds": age,
            }
        )

    return {
        "ttl_seconds": ttl,
        "total_events": len(parsed),
        "accepted_count": accepted,
        "duplicates_suppressed": duplicates_suppressed,
        "expired_replays": expired_replays,
        "dedup_hit_rate_pct": round((duplicates_suppressed / len(parsed) * 100.0) if parsed else 0.0, 2),
        "peak_active_keys": peak_active_keys,
        "estimated_peak_memory_bytes": peak_active_keys * bpk,
        "decisions": decisions,
    }


def estimate_delivery_sla(
    single_attempt_success_pct: float = 85.0,
    base_delay_seconds: float = 2.0,
    multiplier: float = 2.0,
    max_delay_seconds: float = 300.0,
    max_attempts: int = 6,
    jitter: str = "full",
    sla_window_seconds: float = 180.0,
    target_delivery_pct: float = 99.5,
    attempt_latency_seconds: float = 1.2,
) -> dict[str, Any]:
    """Estimate eventual webhook delivery success rate and SLA compliance."""
    p = float(single_attempt_success_pct) / 100.0
    target = float(target_delivery_pct)
    window = float(sla_window_seconds)
    lat = float(attempt_latency_seconds)
    attempts = int(max_attempts)
    jitter_key = str(jitter).strip().lower()

    if p < 0.0 or p > 1.0:
        raise ValueError("single_attempt_success_pct must be between 0 and 100")
    if target < 0.0 or target > 100.0:
        raise ValueError("target_delivery_pct must be between 0 and 100")
    if window <= 0 or lat < 0:
        raise ValueError("sla_window_seconds must be positive and attempt_latency_seconds non-negative")
    if jitter_key not in JITTER_MODES:
        raise ValueError(f"Unsupported jitter mode: {jitter!r}")

    jitter_factor = {"none": 1.0, "full": 0.5, "equal": 0.75, "decorrelated": 0.85}[jitter_key]
    q = 1.0 - p

    expected_elapsed = 0.0
    cum_prob = 0.0
    expected_attempts = 0.0
    sla_prob = 0.0
    attempts_within_sla = 0
    breakdown: list[dict[str, Any]] = []

    for k in range(1, attempts + 1):
        if k > 1:
            nom = min(float(max_delay_seconds), float(base_delay_seconds) * (float(multiplier) ** (k - 2)))
            expected_elapsed += nom * jitter_factor
        expected_elapsed += lat
        prob_k = (q ** (k - 1)) * p
        cum_prob += prob_k
        expected_attempts += k * prob_k
        within = expected_elapsed <= window
        if within:
            sla_prob += prob_k
            attempts_within_sla = k
        breakdown.append(
            {
                "attempt": k,
                "expected_elapsed_seconds": round(expected_elapsed, 2),
                "attempt_success_prob_pct": round(prob_k * 100.0, 4),
                "cumulative_success_pct": round(cum_prob * 100.0, 4),
                "within_sla_window": within,
            }
        )

    remaining_fail = q ** attempts
    expected_attempts += attempts * remaining_fail
    eventual_pct = round(cum_prob * 100.0, 4)
    sla_window_pct = round(sla_prob * 100.0, 4)

    return {
        "single_attempt_success_pct": round(p * 100.0, 2),
        "jitter": jitter_key,
        "max_attempts": attempts,
        "eventual_delivery_pct": eventual_pct,
        "residual_failure_pct": round(remaining_fail * 100.0, 4),
        "expected_attempts": round(expected_attempts, 3),
        "sla_window_seconds": window,
        "attempts_fitting_sla_window": attempts_within_sla,
        "delivery_within_sla_pct": sla_window_pct,
        "target_delivery_pct": target,
        "sla_met": sla_window_pct >= target,
        "eventual_target_met": eventual_pct >= target,
        "attempt_breakdown": breakdown,
    }


TOOL_HANDLERS = {
    "simulate_retry_schedule": simulate_retry_schedule,
    "plan_dlq_thresholds": plan_dlq_thresholds,
    "simulate_idempotency_window": simulate_idempotency_window,
    "estimate_delivery_sla": estimate_delivery_sla,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Webhook Delivery & Retry Backoff Simulator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
