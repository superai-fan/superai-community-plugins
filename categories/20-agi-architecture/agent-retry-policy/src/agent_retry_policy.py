"""Agent tool failure taxonomy classifier, backoff/jitter simulator, and circuit-breaker planner."""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from typing import Any

PLUGIN_ID = "superai-agent-retry-policy"

FAILURE_RULES: list[tuple[str, str, bool, int, str]] = [
    ("rate_limit", r"\b(?:429|rate[ _-]?limit|too many|quota exceeded|throttl)", True, 4, "retry_with_backoff"),
    ("timeout", r"\b(?:408|504|timeout|timed out|deadline exceeded|read timed)", True, 3, "retry_with_backoff"),
    ("transient_server", r"\b(?:500|502|503|unavailable|temporar|bad gateway|connection reset)", True, 3, "retry_with_backoff"),
    ("auth_error", r"\b(?:401|403|unauthorized|forbidden|permission denied|invalid token|expired key)", False, 0, "abort_and_escalate"),
    ("schema_error", r"\b(?:400|422|validation error|invalid json|missing required|schema|type error)", False, 1, "repair_arguments"),
    ("not_found", r"\b(?:404|not found|unknown tool|missing resource)", False, 0, "fallback_or_replan"),
    ("conflict", r"\b(?:409|conflict|version mismatch|etag mismatch|locked)", True, 2, "refresh_and_retry"),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_failure",
        "description": "Classify a tool failure message or status code and recommend a deterministic retry or fallback action.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "error_message": {"type": "string"},
                "status_code": {"type": "integer"},
                "idempotent": {"type": "boolean", "default": True},
            },
            "required": ["error_message"],
        },
    },
    {
        "name": "simulate_backoff",
        "description": "Simulate exponential backoff delays with deterministic jitter against a total latency budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_retries": {"type": "integer", "default": 4},
                "base_delay_ms": {"type": "integer", "default": 200},
                "max_delay_ms": {"type": "integer", "default": 5000},
                "multiplier": {"type": "number", "default": 2.0},
                "jitter": {"type": "string", "enum": ["none", "full", "equal"], "default": "full"},
                "budget_ms": {"type": "integer", "default": 10000},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "evaluate_circuit_breaker",
        "description": "Replay success/failure events through a closed/open/half_open circuit breaker state machine.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "string"}, "description": "Sequence of 'ok' or 'fail' events."},
                "failure_threshold": {"type": "integer", "default": 3},
                "recovery_probes": {"type": "integer", "default": 2},
                "cooldown_events": {"type": "integer", "default": 3},
            },
            "required": ["events"],
        },
    },
    {
        "name": "build_policy_matrix",
        "description": "Audit and compile a declarative retry policy matrix for a suite of agent tools.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}, "description": "List of {name, idempotent, max_retries, fallback_tool}."},
            },
            "required": ["tools"],
        },
    },
]


def classify_failure(error_message: str, status_code: int | None = None, idempotent: bool = True) -> dict[str, Any]:
    """Classify a tool error and emit recommended retry/fallback behavior."""
    if not isinstance(error_message, str):
        raise ValueError("error_message must be a string")
    blob = f"{status_code or ''} {error_message}".strip()
    matched_cat = "unknown"
    retryable = False
    max_retries = 0
    action = "abort_and_escalate"

    for cat, pat, can_retry, rec_retries, rec_action in FAILURE_RULES:
        if re.search(pat, blob, re.IGNORECASE):
            matched_cat = cat
            retryable = can_retry
            max_retries = rec_retries
            action = rec_action
            break

    warning = None
    if retryable and not idempotent:
        retryable = False
        max_retries = 0
        action = "require_idempotency_or_human_review"
        warning = "Error is normally transient, but tool is non-idempotent; blind retry suppressed."

    return {
        "plugin_id": PLUGIN_ID,
        "category": matched_cat,
        "status_code": status_code,
        "idempotent": idempotent,
        "retryable": retryable,
        "recommended_max_retries": max_retries,
        "recommended_action": action,
        "warning": warning,
    }


def simulate_backoff(
    max_retries: int = 4,
    base_delay_ms: int = 200,
    max_delay_ms: int = 5000,
    multiplier: float = 2.0,
    jitter: str = "full",
    budget_ms: int = 10000,
    seed: int = 42,
) -> dict[str, Any]:
    """Simulate deterministic exponential backoff schedules with jitter."""
    if max_retries < 0 or base_delay_ms < 1 or max_delay_ms < base_delay_ms:
        raise ValueError("invalid retry or delay parameters")
    if jitter not in {"none", "full", "equal"}:
        raise ValueError("jitter must be 'none', 'full', or 'equal'")

    rng = random.Random(seed)
    attempts = []
    cumulative = 0
    exceeded_at: int | None = None

    for attempt in range(1, max_retries + 1):
        cap = min(max_delay_ms, int(round(base_delay_ms * (multiplier ** (attempt - 1)))))
        if jitter == "none":
            delay = cap
        elif jitter == "full":
            delay = rng.randint(0, cap)
        else:
            half = cap // 2
            delay = half + rng.randint(0, cap - half)
        cumulative += delay
        over = cumulative > budget_ms
        if over and exceeded_at is None:
            exceeded_at = attempt
        attempts.append({"retry": attempt, "cap_ms": cap, "delay_ms": delay, "cumulative_ms": cumulative, "over_budget": over})

    return {
        "plugin_id": PLUGIN_ID,
        "jitter": jitter,
        "max_retries": max_retries,
        "total_delay_ms": cumulative,
        "budget_ms": budget_ms,
        "within_budget": cumulative <= budget_ms,
        "budget_exceeded_at_retry": exceeded_at,
        "attempts": attempts,
    }


def step_circuit_breaker(
    events: list[str],
    failure_threshold: int = 3,
    recovery_probes: int = 2,
    cooldown_events: int = 3,
) -> dict[str, Any]:
    """Simulate a closed/open/half_open circuit breaker over outcome events."""
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")
    if failure_threshold < 1 or recovery_probes < 1 or cooldown_events < 1:
        raise ValueError("thresholds must be positive integers")

    state = "closed"
    consecutive_fails = 0
    half_open_oks = 0
    open_timer = 0
    trips = 0
    blocked_calls = 0
    trace = []

    for idx, raw_ev in enumerate(events, start=1):
        ev = str(raw_ev).lower()
        allowed = True
        if state == "open":
            open_timer += 1
            if open_timer >= cooldown_events:
                state = "half_open"
                half_open_oks = 0
                open_timer = 0
            else:
                allowed = False
                blocked_calls += 1

        if allowed:
            is_ok = ev in {"ok", "success", "pass"}
            if state == "closed":
                if is_ok:
                    consecutive_fails = 0
                else:
                    consecutive_fails += 1
                    if consecutive_fails >= failure_threshold:
                        state = "open"
                        open_timer = 0
                        trips += 1
            elif state == "half_open":
                if is_ok:
                    half_open_oks += 1
                    if half_open_oks >= recovery_probes:
                        state = "closed"
                        consecutive_fails = 0
                else:
                    state = "open"
                    open_timer = 0
                    trips += 1

        trace.append({"step": idx, "event": ev, "allowed": allowed, "state_after": state})

    return {
        "plugin_id": PLUGIN_ID,
        "final_state": state,
        "trip_count": trips,
        "blocked_call_count": blocked_calls,
        "trace": trace,
    }


def build_policy_matrix(tools: list[dict[str, Any]]) -> dict[str, Any]:
    """Compile and audit retry policies for a suite of agent tools."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    policies = []
    warnings = []
    for tool in tools:
        name = str(tool["name"])
        idempotent = bool(tool.get("idempotent", False))
        max_retries = int(tool.get("max_retries", 2 if idempotent else 0))
        fallback = tool.get("fallback_tool")
        risk = "low"
        if not idempotent and max_retries > 0:
            risk = "high"
            warnings.append({"tool": name, "code": "UNSAFE_NON_IDEMPOTENT_RETRY", "message": f"Non-idempotent tool '{name}' allows {max_retries} automatic retries."})
        elif max_retries > 5:
            risk = "medium"
            warnings.append({"tool": name, "code": "EXCESSIVE_RETRY_CAP", "message": f"Tool '{name}' retry cap ({max_retries}) risks retry storms."})
        policies.append(
            {
                "tool": name,
                "idempotent": idempotent,
                "max_retries": max_retries,
                "fallback_tool": fallback,
                "retryable_categories": ["rate_limit", "timeout", "transient_server"] if idempotent else [],
                "risk": risk,
            }
        )
    return {"plugin_id": PLUGIN_ID, "tool_count": len(policies), "warning_count": len(warnings), "warnings": warnings, "policies": policies}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "classify_failure":
        return classify_failure(
            error_message=args["error_message"],
            status_code=int(args["status_code"]) if args.get("status_code") is not None else None,
            idempotent=bool(args.get("idempotent", True)),
        )
    if name == "simulate_backoff":
        return simulate_backoff(
            max_retries=int(args.get("max_retries", 4)),
            base_delay_ms=int(args.get("base_delay_ms", 200)),
            max_delay_ms=int(args.get("max_delay_ms", 5000)),
            multiplier=float(args.get("multiplier", 2.0)),
            jitter=str(args.get("jitter", "full")),
            budget_ms=int(args.get("budget_ms", 10000)),
            seed=int(args.get("seed", 42)),
        )
    if name == "evaluate_circuit_breaker":
        return step_circuit_breaker(
            events=args["events"],
            failure_threshold=int(args.get("failure_threshold", 3)),
            recovery_probes=int(args.get("recovery_probes", 2)),
            cooldown_events=int(args.get("cooldown_events", 3)),
        )
    if name == "build_policy_matrix":
        return build_policy_matrix(tools=args["tools"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Agent Tool Failure Taxonomy & Retry Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
