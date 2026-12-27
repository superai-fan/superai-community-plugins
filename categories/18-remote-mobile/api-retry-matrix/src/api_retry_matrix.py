"""Mobile Flaky-Network Retry & Circuit Planner - stdlib only.

Evaluates HTTP retry eligibility and idempotency rules, builds exponential
backoff/jitter schedules, simulates circuit-breaker state transitions, and
estimates retry amplification under flaky cellular loss.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-api-retry-matrix"

IDEMPOTENT_METHODS = {"GET", "HEAD", "OPTIONS", "PUT", "DELETE"}
NON_IDEMPOTENT_METHODS = {"POST", "PATCH"}
RETRYABLE_STATUSES: dict[int, str] = {
    408: "Request Timeout",
    425: "Too Early",
    429: "Too Many Requests (honor Retry-After)",
    500: "Internal Server Error",
    502: "Bad Gateway",
    503: "Service Unavailable",
    504: "Gateway Timeout",
}
NON_RETRYABLE_STATUSES = {400, 401, 403, 404, 405, 409, 410, 422}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_retry_decision",
        "description": "Determine whether a failed HTTP call should be retried based on method, status code, attempt index, and idempotency key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "method": {"type": "string", "description": "HTTP method (GET, POST, PUT, PATCH, DELETE, etc.)."},
                "status_code": {"type": "integer", "description": "HTTP response status code (0 for transport timeout)."},
                "has_idempotency_key": {"type": "boolean", "description": "Whether the caller sends an Idempotency-Key header."},
                "attempt": {"type": "integer", "description": "Current 1-based attempt number (default 1)."},
                "max_attempts": {"type": "integer", "description": "Total maximum attempts allowed (default 4)."},
                "retry_after_sec": {"type": "number", "description": "Optional server Retry-After hint in seconds."},
            },
            "required": ["method", "status_code"],
        },
    },
    {
        "name": "build_backoff_schedule",
        "description": "Generate an exponential backoff schedule with full/equal/none jitter and optional Retry-After floor.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_retries": {"type": "integer", "description": "Number of retry delays to produce (1..10, default 4)."},
                "base_ms": {"type": "integer", "description": "Initial delay in ms (default 300)."},
                "cap_ms": {"type": "integer", "description": "Maximum single-delay cap in ms (default 12000)."},
                "multiplier": {"type": "number", "description": "Exponential factor (default 2.0)."},
                "jitter": {"type": "string", "enum": ["none", "equal", "full"], "description": "Jitter strategy (default equal)."},
                "retry_after_sec": {"type": "number", "description": "Optional Retry-After seconds applied to first retry."},
                "seed": {"type": "integer", "description": "Deterministic seed for jitter (default 17)."},
            },
        },
    },
    {
        "name": "simulate_circuit_breaker",
        "description": "Simulate closed/open/half_open circuit-breaker transitions over a sequence of call outcomes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "outcomes": {"type": "array", "items": {"type": "string"}, "description": "Sequence of 'ok' or 'fail' outcomes."},
                "failure_threshold": {"type": "integer", "description": "Consecutive failures to trip open (default 3)."},
                "recovery_probes": {"type": "integer", "description": "Consecutive successes in half_open to close (default 2)."},
                "open_cooldown_calls": {"type": "integer", "description": "Number of calls fast-failed while open before half_open probe (default 3)."},
            },
            "required": ["outcomes"],
        },
    },
    {
        "name": "estimate_retry_amplification",
        "description": "Estimate total request amplification factor and retry-budget consumption for cellular failure rates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "failure_rate": {"type": "number", "description": "Per-attempt failure probability (0.0..0.95)."},
                "max_retries": {"type": "integer", "description": "Max retries per logical call (default 3)."},
                "retry_budget_pct": {"type": "number", "description": "Configured fleet retry budget percentage (default 20.0)."},
                "base_rps": {"type": "number", "description": "Logical baseline calls per second (default 100.0)."},
            },
            "required": ["failure_rate"],
        },
    },
]


def evaluate_retry_decision(
    method: str,
    status_code: int,
    has_idempotency_key: bool = False,
    attempt: int = 1,
    max_attempts: int = 4,
    retry_after_sec: float | None = None,
) -> dict[str, Any]:
    """Evaluate retry safety for an HTTP call considering method, status, and idempotency."""
    m = str(method or "").strip().upper()
    if m not in IDEMPOTENT_METHODS and m not in NON_IDEMPOTENT_METHODS:
        raise ValueError(f"Unsupported HTTP method '{m}'")
    code = int(status_code)
    att = max(1, int(attempt))
    max_att = max(1, int(max_attempts))

    if att >= max_att:
        return {
            "should_retry": False,
            "reason": "max_attempts_exhausted",
            "method": m,
            "status_code": code,
            "idempotent_safe": m in IDEMPOTENT_METHODS or bool(has_idempotency_key),
            "honor_retry_after_sec": 0.0,
        }

    if code == 0:
        # Transport error / connection reset / timeout
        status_retryable = True
        status_label = "Transport Timeout / Reset"
    elif code in RETRYABLE_STATUSES:
        status_retryable = True
        status_label = RETRYABLE_STATUSES[code]
    elif code in NON_RETRYABLE_STATUSES or (200 <= code < 400):
        status_retryable = False
        status_label = f"HTTP {code} non-retryable"
    else:
        status_retryable = False
        status_label = f"HTTP {code} unclassified"

    if not status_retryable:
        return {
            "should_retry": False,
            "reason": f"non_retryable_status ({status_label})",
            "method": m,
            "status_code": code,
            "idempotent_safe": m in IDEMPOTENT_METHODS or bool(has_idempotency_key),
            "honor_retry_after_sec": 0.0,
        }

    idempotent_safe = (m in IDEMPOTENT_METHODS) or bool(has_idempotency_key)
    if not idempotent_safe:
        return {
            "should_retry": False,
            "reason": "non_idempotent_method_without_key",
            "method": m,
            "status_code": code,
            "idempotent_safe": False,
            "honor_retry_after_sec": 0.0,
            "remediation": f"Attach an Idempotency-Key header before enabling automatic retries for {m}.",
        }

    ra = max(0.0, float(retry_after_sec)) if retry_after_sec is not None else 0.0
    return {
        "should_retry": True,
        "reason": f"retryable ({status_label})",
        "method": m,
        "status_code": code,
        "idempotent_safe": True,
        "honor_retry_after_sec": ra,
        "next_attempt": att + 1,
    }


def _det_unit(seed: int, step: int) -> float:
    digest = hashlib.sha256(f"{seed}:{step}".encode("ascii")).digest()
    return int.from_bytes(digest[:4], "big") / 0xFFFFFFFF


def build_backoff_schedule(
    max_retries: int = 4,
    base_ms: int = 300,
    cap_ms: int = 12000,
    multiplier: float = 2.0,
    jitter: str = "equal",
    retry_after_sec: float | None = None,
    seed: int = 17,
) -> dict[str, Any]:
    """Build a deterministic exponential backoff retry schedule."""
    retries = max(1, min(10, int(max_retries)))
    base = max(50, min(60000, int(base_ms)))
    cap = max(base, min(300000, int(cap_ms)))
    mult = max(1.0, min(5.0, float(multiplier)))
    jit = str(jitter or "equal").strip().lower()
    if jit not in ("none", "equal", "full"):
        raise ValueError(f"Unsupported jitter mode '{jit}'")

    schedule: list[dict[str, Any]] = []
    cumulative = 0
    for idx in range(retries):
        raw = min(cap, int(round(base * (mult ** idx))))
        u = _det_unit(seed, idx + 1)
        if jit == "none":
            delay = raw
        elif jit == "equal":
            half = raw / 2.0
            delay = int(round(half + half * u))
        else:
            delay = int(round(raw * u))

        if idx == 0 and retry_after_sec is not None and retry_after_sec > 0:
            delay = max(delay, min(cap, int(round(float(retry_after_sec) * 1000.0))))

        cumulative += delay
        schedule.append(
            {
                "retry": idx + 1,
                "raw_backoff_ms": raw,
                "delay_ms": delay,
                "cumulative_ms": cumulative,
            }
        )

    return {
        "jitter": jit,
        "base_ms": base,
        "cap_ms": cap,
        "total_wait_ms": cumulative,
        "total_wait_sec": round(cumulative / 1000.0, 2),
        "schedule": schedule,
    }


def simulate_circuit_breaker(
    outcomes: list[str],
    failure_threshold: int = 3,
    recovery_probes: int = 2,
    open_cooldown_calls: int = 3,
) -> dict[str, Any]:
    """Simulate circuit-breaker closed/open/half_open transitions."""
    if not isinstance(outcomes, list) or not outcomes:
        raise ValueError("outcomes must be a non-empty list")

    fail_thr = max(1, min(20, int(failure_threshold)))
    probe_req = max(1, min(10, int(recovery_probes)))
    cooldown = max(1, min(50, int(open_cooldown_calls)))

    state = "closed"
    consec_fail = 0
    consec_ok = 0
    open_skip_remaining = 0
    fast_failed = 0
    transitions: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []

    for idx, raw in enumerate(outcomes, start=1):
        out = str(raw).strip().lower()
        if out not in ("ok", "fail"):
            raise ValueError(f"outcomes[{idx - 1}] must be 'ok' or 'fail' (got {raw!r})")

        if state == "open":
            if open_skip_remaining > 0:
                open_skip_remaining -= 1
                fast_failed += 1
                trace.append({"step": idx, "outcome": out, "state": "open", "action": "fast_fail"})
                if open_skip_remaining == 0:
                    transitions.append({"step": idx, "from": "open", "to": "half_open"})
                    state = "half_open"
                    consec_ok = 0
                continue

        if state == "closed":
            if out == "ok":
                consec_fail = 0
                trace.append({"step": idx, "outcome": out, "state": "closed", "action": "pass"})
            else:
                consec_fail += 1
                trace.append({"step": idx, "outcome": out, "state": "closed", "action": "record_fail"})
                if consec_fail >= fail_thr:
                    transitions.append({"step": idx, "from": "closed", "to": "open"})
                    state = "open"
                    open_skip_remaining = cooldown
                    consec_fail = 0
        else:
            # half_open
            if out == "ok":
                consec_ok += 1
                trace.append({"step": idx, "outcome": out, "state": "half_open", "action": "probe_ok"})
                if consec_ok >= probe_req:
                    transitions.append({"step": idx, "from": "half_open", "to": "closed"})
                    state = "closed"
                    consec_ok = 0
                    consec_fail = 0
            else:
                transitions.append({"step": idx, "from": "half_open", "to": "open"})
                state = "open"
                open_skip_remaining = cooldown
                consec_ok = 0
                trace.append({"step": idx, "outcome": out, "state": "open", "action": "probe_failed_reopen"})

    return {
        "final_state": state,
        "total_calls": len(outcomes),
        "fast_failed_calls": fast_failed,
        "transition_count": len(transitions),
        "transitions": transitions,
        "trace": trace,
    }


def estimate_retry_amplification(
    failure_rate: float,
    max_retries: int = 3,
    retry_budget_pct: float = 20.0,
    base_rps: float = 100.0,
) -> dict[str, Any]:
    """Calculate expected traffic amplification and retry-budget compliance."""
    p = float(failure_rate)
    if p < 0.0 or p > 0.95:
        raise ValueError("failure_rate must be between 0.0 and 0.95")
    retries = max(0, min(10, int(max_retries)))
    budget_pct = max(1.0, min(200.0, float(retry_budget_pct)))
    rps = max(0.1, float(base_rps))

    # Geometric series: E[attempts] = sum_{i=0}^{retries} p^i
    expected_attempts = sum(p ** i for i in range(retries + 1))
    extra_retry_pct = (expected_attempts - 1.0) * 100.0
    final_success_prob = 1.0 - (p ** (retries + 1))
    effective_rps = rps * expected_attempts
    budget_exceeded = extra_retry_pct > budget_pct

    return {
        "failure_rate": p,
        "max_retries": retries,
        "expected_attempts_per_call": round(expected_attempts, 4),
        "amplification_factor": round(expected_attempts, 4),
        "extra_retry_pct": round(extra_retry_pct, 2),
        "retry_budget_pct": budget_pct,
        "budget_exceeded": budget_exceeded,
        "final_success_probability": round(final_success_prob, 5),
        "base_rps": rps,
        "effective_rps": round(effective_rps, 2),
        "recommendation": (
            "Retry budget exceeded; trip circuit breaker or reduce max_retries to prevent retry storms."
            if budget_exceeded
            else "Retry amplification stays within configured budget."
        ),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "evaluate_retry_decision":
        return evaluate_retry_decision(
            method=args["method"],
            status_code=args["status_code"],
            has_idempotency_key=args.get("has_idempotency_key", False),
            attempt=args.get("attempt", 1),
            max_attempts=args.get("max_attempts", 4),
            retry_after_sec=args.get("retry_after_sec"),
        )
    if name == "build_backoff_schedule":
        return build_backoff_schedule(
            max_retries=args.get("max_retries", 4),
            base_ms=args.get("base_ms", 300),
            cap_ms=args.get("cap_ms", 12000),
            multiplier=args.get("multiplier", 2.0),
            jitter=args.get("jitter", "equal"),
            retry_after_sec=args.get("retry_after_sec"),
            seed=args.get("seed", 17),
        )
    if name == "simulate_circuit_breaker":
        return simulate_circuit_breaker(
            outcomes=args["outcomes"],
            failure_threshold=args.get("failure_threshold", 3),
            recovery_probes=args.get("recovery_probes", 2),
            open_cooldown_calls=args.get("open_cooldown_calls", 3),
        )
    if name == "estimate_retry_amplification":
        return estimate_retry_amplification(
            failure_rate=args["failure_rate"],
            max_retries=args.get("max_retries", 3),
            retry_budget_pct=args.get("retry_budget_pct", 20.0),
            base_rps=args.get("base_rps", 100.0),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mobile Flaky-Network Retry & Circuit Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
