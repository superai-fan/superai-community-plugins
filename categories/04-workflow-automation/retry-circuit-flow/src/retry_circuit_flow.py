"""Pure-stdlib resilience policy simulator: backoff, circuit breaker, rate limiter, SLA retry budget."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-retry-circuit-flow"

_VALID_STRATEGIES = ("constant", "linear", "exponential", "fibonacci", "decorrelated_jitter")
_VALID_JITTER = ("none", "full", "equal")
_VALID_OUTCOMES = ("success", "failure", "timeout")
_VALID_LIMITER_MODES = ("token_bucket", "sliding_window")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_backoff_schedule",
        "description": "Generate a deterministic backoff retry schedule with optional jitter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "strategy": {"type": "string", "enum": list(_VALID_STRATEGIES)},
                "attempts": {"type": "integer", "minimum": 1, "maximum": 50},
                "base_delay_ms": {"type": "number", "minimum": 1},
                "max_delay_ms": {"type": "number", "minimum": 1},
                "multiplier": {"type": "number", "minimum": 1},
                "jitter": {"type": "string", "enum": list(_VALID_JITTER)},
                "seed": {"type": "integer"},
            },
            "required": ["attempts"],
        },
    },
    {
        "name": "simulate_circuit_breaker",
        "description": "Simulate a deterministic circuit-breaker state machine over outcome events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "outcomes": {"type": "array"},
                "failure_threshold": {"type": "integer", "minimum": 1},
                "success_threshold": {"type": "integer", "minimum": 1},
                "recovery_timeout_ms": {"type": "number", "minimum": 0},
                "half_open_max_calls": {"type": "integer", "minimum": 1},
                "sliding_window_size": {"type": "integer", "minimum": 1},
                "failure_rate_threshold": {"type": "number", "minimum": 0, "maximum": 1},
                "default_step_ms": {"type": "number", "minimum": 0},
            },
            "required": ["outcomes"],
        },
    },
    {
        "name": "simulate_rate_limiter",
        "description": "Simulate token-bucket or sliding-window rate limiting over request events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": list(_VALID_LIMITER_MODES)},
                "events": {"type": "array"},
                "capacity": {"type": "number", "minimum": 1},
                "refill_rate_per_sec": {"type": "number", "minimum": 0.001},
                "window_ms": {"type": "number", "minimum": 1},
                "max_requests": {"type": "integer", "minimum": 1},
            },
            "required": ["mode", "events"],
        },
    },
    {
        "name": "analyze_retry_budget",
        "description": "Analyze SLA retry budget, load amplification factor, and storm risk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_rps": {"type": "number", "minimum": 0.01},
                "error_rate": {"type": "number", "minimum": 0, "maximum": 1},
                "max_retries": {"type": "integer", "minimum": 0},
                "retry_budget_ratio": {"type": "number", "minimum": 0},
                "base_delay_ms": {"type": "number", "minimum": 0},
                "multiplier": {"type": "number", "minimum": 1},
                "max_delay_ms": {"type": "number", "minimum": 0},
                "request_timeout_ms": {"type": "number", "minimum": 1},
                "sla_target": {"type": "number", "minimum": 0, "maximum": 1},
            },
            "required": ["baseline_rps", "error_rate", "max_retries"],
        },
    },
    {
        "name": "evaluate_resilience_policy",
        "description": "Audit a combined retry, circuit-breaker, and rate-limit configuration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
]


def _round_num(value: float, digits: int = 3) -> float:
    return round(float(value), digits)


def _fib_value(index: int) -> int:
    a, b = 1, 2
    for _ in range(index):
        a, b = b, a + b
    return a


def generate_backoff_schedule(
    attempts: int,
    strategy: str = "exponential",
    base_delay_ms: float = 200.0,
    max_delay_ms: float = 30000.0,
    multiplier: float = 2.0,
    jitter: str = "none",
    seed: int | None = None,
) -> dict[str, Any]:
    """Generate a deterministic retry backoff delay schedule."""
    if not isinstance(attempts, int) or isinstance(attempts, bool) or not (1 <= attempts <= 50):
        raise ValueError("attempts must be an integer between 1 and 50")
    if strategy not in _VALID_STRATEGIES:
        raise ValueError(f"strategy must be one of {_VALID_STRATEGIES}")
    if jitter not in _VALID_JITTER:
        raise ValueError(f"jitter must be one of {_VALID_JITTER}")
    if base_delay_ms <= 0 or max_delay_ms <= 0:
        raise ValueError("base_delay_ms and max_delay_ms must be positive")
    if multiplier < 1.0:
        raise ValueError("multiplier must be >= 1.0")
    if max_delay_ms < base_delay_ms:
        raise ValueError("max_delay_ms must be >= base_delay_ms")

    rng = random.Random(seed)
    entries: list[dict[str, Any]] = []
    cumulative_ms = 0.0
    prev_sleep = base_delay_ms

    for idx in range(attempts):
        if strategy == "constant":
            raw = base_delay_ms
        elif strategy == "linear":
            raw = base_delay_ms * (idx + 1)
        elif strategy == "exponential":
            raw = base_delay_ms * (multiplier ** idx)
        elif strategy == "fibonacci":
            raw = base_delay_ms * _fib_value(idx)
        else:
            upper = max(base_delay_ms, prev_sleep * 3.0)
            raw = rng.uniform(base_delay_ms, upper)

        capped = min(raw, max_delay_ms)
        if strategy == "decorrelated_jitter":
            delay = capped
            prev_sleep = delay
        elif jitter == "full":
            delay = rng.uniform(0.0, capped)
        elif jitter == "equal":
            half = capped / 2.0
            delay = half + rng.uniform(0.0, half)
        else:
            delay = capped

        cumulative_ms += delay
        entries.append({
            "attempt": idx + 1,
            "raw_delay_ms": _round_num(raw),
            "capped_delay_ms": _round_num(capped),
            "scheduled_delay_ms": _round_num(delay),
            "cumulative_wait_ms": _round_num(cumulative_ms),
        })

    delays = [e["scheduled_delay_ms"] for e in entries]
    return {
        "strategy": strategy,
        "jitter": jitter,
        "attempts": attempts,
        "base_delay_ms": _round_num(base_delay_ms),
        "max_delay_ms": _round_num(max_delay_ms),
        "multiplier": _round_num(multiplier),
        "seed": seed,
        "schedule": entries,
        "total_wait_ms": _round_num(cumulative_ms),
        "min_delay_ms": min(delays),
        "max_scheduled_delay_ms": max(delays),
        "avg_delay_ms": _round_num(sum(delays) / len(delays)),
    }


def _normalize_outcome_events(outcomes: list[Any], default_step_ms: float) -> list[dict[str, Any]]:
    if not isinstance(outcomes, list) or not outcomes:
        raise ValueError("outcomes must be a non-empty list")
    normalized: list[dict[str, Any]] = []
    current_t = 0.0
    for idx, item in enumerate(outcomes):
        if isinstance(item, str):
            result = item.strip().lower()
            if result not in _VALID_OUTCOMES:
                raise ValueError(f"outcome at index {idx} must be one of {_VALID_OUTCOMES}")
            t_ms = current_t
            current_t += default_step_ms
        elif isinstance(item, dict):
            result = str(item.get("outcome", "")).strip().lower()
            if result not in _VALID_OUTCOMES:
                raise ValueError(f"outcome at index {idx} must be one of {_VALID_OUTCOMES}")
            if "t_ms" in item:
                t_ms = float(item["t_ms"])
                if t_ms < current_t and idx > 0:
                    raise ValueError("event timestamps t_ms must be non-decreasing")
                current_t = t_ms
            else:
                t_ms = current_t
                current_t += default_step_ms
        else:
            raise ValueError(f"outcome at index {idx} must be a string or object")
        normalized.append({"index": idx, "t_ms": _round_num(t_ms), "outcome": result})
    return normalized


def simulate_circuit_breaker(
    outcomes: list[Any],
    failure_threshold: int = 3,
    success_threshold: int = 2,
    recovery_timeout_ms: float = 10000.0,
    half_open_max_calls: int = 2,
    sliding_window_size: int | None = None,
    failure_rate_threshold: float | None = None,
    default_step_ms: float = 1000.0,
) -> dict[str, Any]:
    """Simulate a deterministic closed/open/half_open circuit breaker."""
    if failure_threshold < 1 or success_threshold < 1 or half_open_max_calls < 1:
        raise ValueError("thresholds and half_open_max_calls must be >= 1")
    if recovery_timeout_ms < 0 or default_step_ms < 0:
        raise ValueError("recovery_timeout_ms and default_step_ms must be >= 0")
    if sliding_window_size is not None and sliding_window_size < 1:
        raise ValueError("sliding_window_size must be >= 1")
    if failure_rate_threshold is not None and not (0.0 < failure_rate_threshold <= 1.0):
        raise ValueError("failure_rate_threshold must be in (0, 1]")

    events = _normalize_outcome_events(outcomes, default_step_ms)
    ctx: dict[str, Any] = {
        "mode": "closed",
        "consecutive_failures": 0,
        "consecutive_successes": 0,
        "opened_at_ms": None,
        "half_open_calls": 0,
    }
    window: deque[bool] = deque(maxlen=sliding_window_size) if sliding_window_size else deque()

    trace: list[dict[str, Any]] = []
    transitions: list[dict[str, Any]] = []
    counts = {"allowed": 0, "rejected": 0, "success": 0, "failure": 0}

    def transition(new_mode: str, t_ms: float, reason: str) -> None:
        if new_mode == ctx["mode"]:
            return
        old_mode = ctx["mode"]
        ctx["mode"] = new_mode
        transitions.append({"t_ms": _round_num(t_ms), "from": old_mode, "to": new_mode, "reason": reason})
        if new_mode == "open":
            ctx["opened_at_ms"] = t_ms
            ctx["consecutive_successes"] = 0
            ctx["half_open_calls"] = 0
        elif new_mode == "half_open":
            ctx["consecutive_successes"] = 0
            ctx["half_open_calls"] = 0
        elif new_mode == "closed":
            ctx["consecutive_failures"] = 0
            ctx["consecutive_successes"] = 0
            ctx["opened_at_ms"] = None
            ctx["half_open_calls"] = 0
            window.clear()

    for ev in events:
        t_ms = float(ev["t_ms"])
        outcome = ev["outcome"]
        is_failure = outcome in ("failure", "timeout")

        if ctx["mode"] == "open" and ctx["opened_at_ms"] is not None and (t_ms - ctx["opened_at_ms"]) >= recovery_timeout_ms:
            transition("half_open", t_ms, "recovery_timeout_elapsed")

        if ctx["mode"] == "open":
            counts["rejected"] += 1
            trace.append({
                "index": ev["index"],
                "t_ms": _round_num(t_ms),
                "outcome": outcome,
                "action": "reject",
                "state_before": "open",
                "state_after": "open",
                "reason": "circuit_open",
            })
            continue

        if ctx["mode"] == "half_open" and ctx["half_open_calls"] >= half_open_max_calls:
            counts["rejected"] += 1
            trace.append({
                "index": ev["index"],
                "t_ms": _round_num(t_ms),
                "outcome": outcome,
                "action": "reject",
                "state_before": "half_open",
                "state_after": "half_open",
                "reason": "half_open_probe_limit",
            })
            continue

        before = ctx["mode"]
        counts["allowed"] += 1
        if is_failure:
            counts["failure"] += 1
        else:
            counts["success"] += 1

        if ctx["mode"] == "closed":
            if sliding_window_size:
                window.append(is_failure)
                fail_count = sum(1 for flag in window if flag)
                rate = fail_count / len(window)
                rate_tripped = (
                    failure_rate_threshold is not None
                    and len(window) == sliding_window_size
                    and rate >= failure_rate_threshold
                )
                count_tripped = failure_rate_threshold is None and fail_count >= failure_threshold
                if rate_tripped or count_tripped:
                    reason = "window_failure_rate_exceeded" if rate_tripped else "window_failure_threshold_reached"
                    transition("open", t_ms, reason)
            elif is_failure:
                ctx["consecutive_failures"] += 1
                if ctx["consecutive_failures"] >= failure_threshold:
                    transition("open", t_ms, "consecutive_failures_reached")
            else:
                ctx["consecutive_failures"] = 0
        elif ctx["mode"] == "half_open":
            ctx["half_open_calls"] += 1
            if is_failure:
                transition("open", t_ms, "half_open_probe_failed")
            else:
                ctx["consecutive_successes"] += 1
                if ctx["consecutive_successes"] >= success_threshold:
                    transition("closed", t_ms, "half_open_probes_succeeded")

        trace.append({
            "index": ev["index"],
            "t_ms": _round_num(t_ms),
            "outcome": outcome,
            "action": "allow",
            "state_before": before,
            "state_after": ctx["mode"],
        })

    return {
        "final_state": ctx["mode"],
        "summary": counts,
        "open_count": sum(1 for tr in transitions if tr["to"] == "open"),
        "half_open_count": sum(1 for tr in transitions if tr["to"] == "half_open"),
        "close_count": sum(1 for tr in transitions if tr["to"] == "closed"),
        "transitions": transitions,
        "trace": trace,
    }


def _normalize_limiter_events(events: list[Any]) -> list[dict[str, Any]]:
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")
    normalized: list[dict[str, Any]] = []
    last_t = -math.inf
    for idx, item in enumerate(events):
        if isinstance(item, (int, float)) and not isinstance(item, bool):
            t_ms = float(item)
            cost = 1.0
            key = "global"
        elif isinstance(item, dict):
            t_ms = float(item["t_ms"])
            cost = float(item.get("cost", 1.0))
            key = str(item.get("key", "global"))
            if cost <= 0:
                raise ValueError(f"event cost at index {idx} must be > 0")
        else:
            raise ValueError(f"event at index {idx} must be a number (t_ms) or object")
        if t_ms < last_t:
            raise ValueError("event timestamps t_ms must be non-decreasing")
        last_t = t_ms
        normalized.append({"index": idx, "t_ms": t_ms, "cost": cost, "key": key})
    return normalized


def simulate_rate_limiter(
    mode: str,
    events: list[Any],
    capacity: float = 5.0,
    refill_rate_per_sec: float = 1.0,
    window_ms: float = 1000.0,
    max_requests: int = 5,
) -> dict[str, Any]:
    """Simulate token-bucket or sliding-window-log rate limiting."""
    if mode not in _VALID_LIMITER_MODES:
        raise ValueError(f"mode must be one of {_VALID_LIMITER_MODES}")
    norm_events = _normalize_limiter_events(events)

    decisions: list[dict[str, Any]] = []
    allowed_count = 0
    denied_count = 0
    per_key_stats: dict[str, dict[str, int]] = {}

    if mode == "token_bucket":
        if capacity < 1 or refill_rate_per_sec <= 0:
            raise ValueError("capacity must be >= 1 and refill_rate_per_sec must be > 0")
        buckets: dict[str, tuple[float, float]] = {}
        for ev in norm_events:
            key = ev["key"]
            t_ms = ev["t_ms"]
            cost = ev["cost"]
            tokens, last_t = buckets.get(key, (float(capacity), t_ms))
            elapsed_sec = max(0.0, (t_ms - last_t) / 1000.0)
            tokens = min(float(capacity), tokens + elapsed_sec * refill_rate_per_sec)
            stats = per_key_stats.setdefault(key, {"allowed": 0, "denied": 0})
            if tokens >= cost:
                tokens -= cost
                allowed = True
                retry_after_ms = 0.0
                allowed_count += 1
                stats["allowed"] += 1
            else:
                allowed = False
                deficit = cost - tokens
                retry_after_ms = (deficit / refill_rate_per_sec) * 1000.0
                denied_count += 1
                stats["denied"] += 1
            buckets[key] = (tokens, t_ms)
            decisions.append({
                "index": ev["index"],
                "t_ms": _round_num(t_ms),
                "key": key,
                "cost": _round_num(cost),
                "allowed": allowed,
                "tokens_remaining": _round_num(tokens),
                "retry_after_ms": _round_num(retry_after_ms),
            })
    else:
        if window_ms <= 0 or max_requests < 1:
            raise ValueError("window_ms must be > 0 and max_requests must be >= 1")
        logs: dict[str, deque[float]] = {}
        for ev in norm_events:
            key = ev["key"]
            t_ms = ev["t_ms"]
            q = logs.setdefault(key, deque())
            cutoff = t_ms - window_ms
            while q and q[0] <= cutoff:
                q.popleft()
            stats = per_key_stats.setdefault(key, {"allowed": 0, "denied": 0})
            if len(q) < max_requests:
                q.append(t_ms)
                allowed = True
                retry_after_ms = 0.0
                allowed_count += 1
                stats["allowed"] += 1
            else:
                allowed = False
                retry_after_ms = max(0.0, (q[0] + window_ms) - t_ms)
                denied_count += 1
                stats["denied"] += 1
            decisions.append({
                "index": ev["index"],
                "t_ms": _round_num(t_ms),
                "key": key,
                "allowed": allowed,
                "window_count": len(q),
                "remaining_quota": max(0, max_requests - len(q)),
                "retry_after_ms": _round_num(retry_after_ms),
            })

    total = allowed_count + denied_count
    return {
        "mode": mode,
        "total_events": total,
        "allowed": allowed_count,
        "denied": denied_count,
        "allow_ratio": _round_num(allowed_count / total, 4),
        "per_key": per_key_stats,
        "decisions": decisions,
    }


def analyze_retry_budget(
    baseline_rps: float,
    error_rate: float,
    max_retries: int,
    retry_budget_ratio: float = 0.2,
    base_delay_ms: float = 200.0,
    multiplier: float = 2.0,
    max_delay_ms: float = 5000.0,
    request_timeout_ms: float = 1000.0,
    sla_target: float = 0.999,
) -> dict[str, Any]:
    """Calculate SLA retry budget, load amplification, and storm risk."""
    if baseline_rps <= 0:
        raise ValueError("baseline_rps must be > 0")
    if not (0.0 <= error_rate <= 1.0):
        raise ValueError("error_rate must be between 0 and 1")
    if max_retries < 0:
        raise ValueError("max_retries must be >= 0")
    if retry_budget_ratio < 0:
        raise ValueError("retry_budget_ratio must be >= 0")
    if request_timeout_ms <= 0:
        raise ValueError("request_timeout_ms must be > 0")
    if not (0.0 <= sla_target < 1.0):
        raise ValueError("sla_target must be in [0, 1)")

    # Expected extra attempts per original request assuming independent failure probability p.
    if error_rate == 0.0 or max_retries == 0:
        expected_retries_per_req = 0.0
    else:
        expected_retries_per_req = sum(error_rate ** k for k in range(1, max_retries + 1))

    amplification = 1.0 + expected_retries_per_req
    retry_rps = baseline_rps * expected_retries_per_req
    budget_rps = baseline_rps * retry_budget_ratio
    within_budget = retry_rps <= budget_rps + 1e-9

    effective_failure_prob = error_rate ** (max_retries + 1)
    effective_success_rate = 1.0 - effective_failure_prob
    meets_sla = effective_success_rate >= sla_target

    backoff_total_ms = sum(
        min(base_delay_ms * (multiplier ** i), max_delay_ms) for i in range(max_retries)
    )
    worst_case_latency_ms = request_timeout_ms * (max_retries + 1) + backoff_total_ms

    # Determine highest retry count that stays within retry_budget_ratio.
    safe_max_retries = 0
    for candidate in range(1, max_retries + 1):
        extra = sum(error_rate ** k for k in range(1, candidate + 1))
        if extra <= retry_budget_ratio + 1e-9:
            safe_max_retries = candidate
        else:
            break

    if amplification >= 2.0 or retry_rps > budget_rps * 2.0:
        storm_risk = "high"
    elif not within_budget or amplification >= 1.35:
        storm_risk = "medium"
    else:
        storm_risk = "low"

    recommendations: list[str] = []
    if not within_budget:
        recommendations.append(
            f"Reduce max_retries from {max_retries} to {safe_max_retries} or shed load when error_rate exceeds {retry_budget_ratio:.2f}."
        )
    if storm_risk in ("medium", "high"):
        recommendations.append("Pair retries with a circuit breaker and full/decorrelated jitter to dampen retry amplification.")
    if worst_case_latency_ms > request_timeout_ms * 4:
        recommendations.append("Cap total retry deadline below caller SLA timeout to avoid cascading timeouts.")
    if not meets_sla and error_rate > 0:
        recommendations.append("Independent retries alone cannot meet sla_target; improve upstream reliability or add fallback.")

    return {
        "baseline_rps": _round_num(baseline_rps),
        "error_rate": _round_num(error_rate, 4),
        "max_retries": max_retries,
        "expected_retries_per_request": _round_num(expected_retries_per_req, 4),
        "load_amplification_factor": _round_num(amplification, 4),
        "retry_rps": _round_num(retry_rps),
        "budget_rps": _round_num(budget_rps),
        "within_budget": within_budget,
        "safe_max_retries": safe_max_retries,
        "effective_success_rate": _round_num(effective_success_rate, 6),
        "sla_target": _round_num(sla_target, 6),
        "meets_sla_assuming_independence": meets_sla,
        "worst_case_latency_ms": _round_num(worst_case_latency_ms),
        "retry_storm_risk": storm_risk,
        "recommendations": recommendations,
    }


def evaluate_resilience_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit a combined retry, circuit-breaker, and rate-limit configuration."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")

    findings: list[dict[str, str]] = []
    score = 100

    def add_finding(severity: str, code: str, message: str) -> None:
        nonlocal score
        penalty = 25 if severity == "high" else 12 if severity == "medium" else 5
        score = max(0, score - penalty)
        findings.append({"severity": severity, "code": code, "message": message})

    retry = policy.get("retry", {})
    cb = policy.get("circuit_breaker", {})
    rl = policy.get("rate_limit", {})
    timeout_ms = float(policy.get("caller_timeout_ms", 0) or 0)

    if isinstance(retry, dict) and retry.get("enabled", True):
        max_retries = int(retry.get("max_retries", 0))
        jitter = str(retry.get("jitter", "none")).lower()
        max_delay = retry.get("max_delay_ms")
        base_delay = float(retry.get("base_delay_ms", 100))
        mult = float(retry.get("multiplier", 2.0))
        if max_retries > 5:
            add_finding("high", "excessive_retries", "max_retries > 5 risks cascading retry storms.")
        if max_retries > 0 and jitter == "none":
            add_finding("medium", "missing_jitter", "Retries without jitter can cause synchronized thundering herds.")
        if max_delay is None or float(max_delay) <= 0:
            add_finding("medium", "uncapped_backoff", "Set max_delay_ms to cap exponential growth.")
        if timeout_ms > 0 and max_retries > 0:
            cap = float(max_delay) if max_delay else base_delay * (mult ** max_retries)
            total_wait = sum(min(base_delay * (mult ** i), cap) for i in range(max_retries))
            if total_wait >= timeout_ms:
                add_finding("high", "backoff_exceeds_timeout", "Cumulative retry delay meets or exceeds caller_timeout_ms.")
    else:
        add_finding("low", "retry_disabled", "Retry policy is disabled; transient blips will surface directly.")

    if isinstance(cb, dict) and cb.get("enabled", False):
        if int(cb.get("failure_threshold", 0)) < 1:
            add_finding("medium", "invalid_failure_threshold", "Circuit breaker failure_threshold must be >= 1.")
        if float(cb.get("recovery_timeout_ms", 0)) <= 0:
            add_finding("medium", "zero_recovery_timeout", "recovery_timeout_ms should be > 0 to give upstream time to recover.")
        if int(cb.get("half_open_max_calls", 1)) > 20:
            add_finding("low", "wide_half_open_probe", "half_open_max_calls is large; consider smaller probe bursts.")
    else:
        add_finding("high", "missing_circuit_breaker", "Circuit breaker is disabled; downstream outages can saturate callers.")

    if isinstance(rl, dict) and rl.get("enabled", False):
        if str(rl.get("mode", "")) not in _VALID_LIMITER_MODES:
            add_finding("medium", "unknown_limiter_mode", f"Rate limiter mode must be one of {_VALID_LIMITER_MODES}.")
    else:
        add_finding("medium", "missing_rate_limiter", "Rate limiter is disabled; burst traffic may overwhelm shared dependencies.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "verdict": verdict,
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_backoff_schedule":
            result = generate_backoff_schedule(
                attempts=int(args["attempts"]),
                strategy=str(args.get("strategy", "exponential")),
                base_delay_ms=float(args.get("base_delay_ms", 200.0)),
                max_delay_ms=float(args.get("max_delay_ms", 30000.0)),
                multiplier=float(args.get("multiplier", 2.0)),
                jitter=str(args.get("jitter", "none")),
                seed=int(args["seed"]) if args.get("seed") is not None else None,
            )
        elif tool_name == "simulate_circuit_breaker":
            result = simulate_circuit_breaker(
                outcomes=args["outcomes"],
                failure_threshold=int(args.get("failure_threshold", 3)),
                success_threshold=int(args.get("success_threshold", 2)),
                recovery_timeout_ms=float(args.get("recovery_timeout_ms", 10000.0)),
                half_open_max_calls=int(args.get("half_open_max_calls", 2)),
                sliding_window_size=int(args["sliding_window_size"]) if args.get("sliding_window_size") is not None else None,
                failure_rate_threshold=float(args["failure_rate_threshold"]) if args.get("failure_rate_threshold") is not None else None,
                default_step_ms=float(args.get("default_step_ms", 1000.0)),
            )
        elif tool_name == "simulate_rate_limiter":
            result = simulate_rate_limiter(
                mode=str(args["mode"]),
                events=args["events"],
                capacity=float(args.get("capacity", 5.0)),
                refill_rate_per_sec=float(args.get("refill_rate_per_sec", 1.0)),
                window_ms=float(args.get("window_ms", 1000.0)),
                max_requests=int(args.get("max_requests", 5)),
            )
        elif tool_name == "analyze_retry_budget":
            result = analyze_retry_budget(
                baseline_rps=float(args["baseline_rps"]),
                error_rate=float(args["error_rate"]),
                max_retries=int(args["max_retries"]),
                retry_budget_ratio=float(args.get("retry_budget_ratio", 0.2)),
                base_delay_ms=float(args.get("base_delay_ms", 200.0)),
                multiplier=float(args.get("multiplier", 2.0)),
                max_delay_ms=float(args.get("max_delay_ms", 5000.0)),
                request_timeout_ms=float(args.get("request_timeout_ms", 1000.0)),
                sla_target=float(args.get("sla_target", 0.999)),
            )
        elif tool_name == "evaluate_resilience_policy":
            result = evaluate_resilience_policy(args["policy"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Resilience policy simulator and calculator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
