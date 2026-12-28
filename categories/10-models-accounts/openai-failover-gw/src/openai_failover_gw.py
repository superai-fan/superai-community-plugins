"""OpenAI-compatible multi-gateway failover router with health scoring and circuit breaker.

Pure Python 3.12 stdlib implementation. Performs no network I/O; callers supply a
pluggable transport callable or outcome simulation map.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any, Callable

PLUGIN_ID = "superai-openai-failover-gw"
RETRYABLE_STATUS_CODES = frozenset({408, 409, 425, 429, 500, 502, 503, 504})
VALID_STRATEGIES = frozenset({"priority", "weighted", "lowest_latency"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_route",
        "description": "Score gateways, apply circuit breaker gating, order failover chain, and compute retry/backoff delays.",
        "inputSchema": {
            "type": "object",
            "required": ["gateways"],
            "properties": {
                "gateways": {"type": "array", "items": {"type": "object"}},
                "strategy": {"type": "string", "enum": ["priority", "weighted", "lowest_latency"], "default": "priority"},
                "model": {"type": "string"},
                "now_ts": {"type": "number", "default": 0.0},
                "recovery_timeout_s": {"type": "number", "minimum": 0, "default": 30.0},
                "max_attempts": {"type": "integer", "minimum": 1, "default": 3},
                "base_backoff_ms": {"type": "number", "minimum": 0, "default": 250.0},
                "max_backoff_ms": {"type": "number", "minimum": 0, "default": 5000.0},
                "jitter_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.2},
                "routing_key": {"type": "string", "default": ""},
            },
        },
    },
    {
        "name": "record_gateway_outcome",
        "description": "Update a gateway's health metrics and circuit-breaker state after a call outcome.",
        "inputSchema": {
            "type": "object",
            "required": ["gateway", "outcome"],
            "properties": {
                "gateway": {"type": "object"},
                "outcome": {"type": "string", "enum": ["success", "failure"]},
                "latency_ms": {"type": "number", "minimum": 0},
                "status_code": {"type": "integer"},
                "now_ts": {"type": "number", "default": 0.0},
                "failure_threshold": {"type": "integer", "minimum": 1, "default": 3},
                "recovery_timeout_s": {"type": "number", "minimum": 0, "default": 30.0},
                "half_open_successes": {"type": "integer", "minimum": 1, "default": 2},
                "error": {"type": "string"},
            },
        },
    },
    {
        "name": "simulate_failover",
        "description": "Run a failover route plan against simulated per-gateway outcome specs.",
        "inputSchema": {
            "type": "object",
            "required": ["gateways", "simulated_outcomes"],
            "properties": {
                "gateways": {"type": "array", "items": {"type": "object"}},
                "simulated_outcomes": {"type": "object"},
                "strategy": {"type": "string", "enum": ["priority", "weighted", "lowest_latency"], "default": "priority"},
                "model": {"type": "string"},
                "max_attempts": {"type": "integer", "minimum": 1, "default": 3},
                "base_backoff_ms": {"type": "number", "minimum": 0, "default": 200.0},
                "max_backoff_ms": {"type": "number", "minimum": 0, "default": 4000.0},
                "jitter_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0},
                "now_ts": {"type": "number", "default": 0.0},
                "recovery_timeout_s": {"type": "number", "minimum": 0, "default": 30.0},
            },
        },
    },
]


def _effective_state(gw: dict[str, Any], now_ts: float, recovery_timeout_s: float) -> str:
    state = str(gw.get("circuit_state", "closed"))
    if state == "open":
        opened_at = gw.get("opened_at")
        if opened_at is not None and (now_ts - float(opened_at)) >= recovery_timeout_s:
            return "half_open"
        return "open"
    return state if state in {"closed", "half_open"} else "closed"


def compute_health_score(gw: dict[str, Any], effective_state: str) -> float:
    """Compute a normalized 0..100 health score for a gateway entry."""
    if not gw.get("enabled", True) or effective_state == "open":
        return 0.0
    successes = max(0, int(gw.get("success_count", 0)))
    failures = max(0, int(gw.get("failure_count", 0)))
    total = successes + failures
    # Laplace-smoothed success rate avoids penalizing brand-new gateways.
    success_rate = (successes + 2.0) / (total + 2.0)
    latency_ms = max(0.0, float(gw.get("avg_latency_ms", 250.0)))
    latency_factor = 1.0 / (1.0 + latency_ms / 1000.0)
    consecutive_failures = max(0, int(gw.get("consecutive_failures", 0)))
    failure_penalty = min(0.6, consecutive_failures * 0.15)
    state_multiplier = 0.7 if effective_state == "half_open" else 1.0
    raw = (0.72 * success_rate + 0.28 * latency_factor) * (1.0 - failure_penalty) * state_multiplier
    return round(max(0.0, min(100.0, raw * 100.0)), 2)


def _supports_model(gw: dict[str, Any], model: str | None) -> bool:
    if not model:
        return True
    models = gw.get("models")
    if not models:
        return True
    return model in set(str(m) for m in models)


def _deterministic_jitter(seed: str, attempt: int, jitter_ratio: float) -> float:
    if jitter_ratio <= 0:
        return 1.0
    digest = hashlib.sha256(f"{seed}:{attempt}".encode("utf-8")).digest()
    unit = (int.from_bytes(digest[:4], "big") / 0xFFFFFFFF) * 2.0 - 1.0
    return max(0.0, 1.0 + unit * jitter_ratio)


def build_backoff_schedule(
    attempts: int,
    base_backoff_ms: float = 250.0,
    max_backoff_ms: float = 5000.0,
    jitter_ratio: float = 0.2,
    seed: str = "default",
) -> list[float]:
    """Return delay in milliseconds before retry attempt 1..attempts-1."""
    if attempts <= 1:
        return []
    delays: list[float] = []
    for idx in range(attempts - 1):
        exp = min(max_backoff_ms, base_backoff_ms * (2 ** idx))
        factor = _deterministic_jitter(seed, idx, jitter_ratio)
        delays.append(round(min(max_backoff_ms, exp * factor), 2))
    return delays


def _weighted_rank_key(gw: dict[str, Any], routing_key: str) -> float:
    weight = max(0.01, float(gw.get("weight", 1.0)))
    health_bias = max(0.1, float(gw.get("health_score", 50.0)) / 100.0)
    digest = hashlib.sha256(f"{routing_key}:{gw['id']}".encode("utf-8")).digest()
    # Rendezvous / Efraimidis-Spirakis deterministic score.
    u = max(1e-9, int.from_bytes(digest[:8], "big") / float(1 << 64))
    return u ** (1.0 / (weight * health_bias))


def plan_route(
    gateways: list[dict[str, Any]],
    *,
    strategy: str = "priority",
    model: str | None = None,
    now_ts: float = 0.0,
    recovery_timeout_s: float = 30.0,
    max_attempts: int = 3,
    base_backoff_ms: float = 250.0,
    max_backoff_ms: float = 5000.0,
    jitter_ratio: float = 0.2,
    routing_key: str = "",
) -> dict[str, Any]:
    """Score gateways, filter unavailable entries, and return an ordered failover plan."""
    if not isinstance(gateways, list) or not gateways:
        raise ValueError("gateways must be a non-empty list")
    if strategy not in VALID_STRATEGIES:
        raise ValueError(f"Unsupported strategy: {strategy!r}")
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")
    if base_backoff_ms < 0 or max_backoff_ms < 0:
        raise ValueError("backoff values must be >= 0")

    eligible: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for raw in gateways:
        gw_id = str(raw.get("id", "")).strip()
        if not gw_id:
            raise ValueError("Each gateway must include a non-empty 'id'")
        eff_state = _effective_state(raw, now_ts, recovery_timeout_s)
        score = compute_health_score(raw, eff_state)
        entry = {
            "id": gw_id,
            "base_url": str(raw.get("base_url", "")),
            "priority": int(raw.get("priority", 100)),
            "weight": max(0.0, float(raw.get("weight", 1.0))),
            "avg_latency_ms": float(raw.get("avg_latency_ms", 250.0)),
            "effective_state": eff_state,
            "health_score": score,
        }
        if not raw.get("enabled", True):
            skipped.append({"id": gw_id, "reason": "disabled"})
        elif eff_state == "open":
            skipped.append({"id": gw_id, "reason": "circuit_open"})
        elif not _supports_model(raw, model):
            skipped.append({"id": gw_id, "reason": "model_not_supported"})
        else:
            eligible.append(entry)

    if strategy == "priority":
        eligible.sort(key=lambda g: (g["priority"], -g["health_score"], g["avg_latency_ms"], g["id"]))
    elif strategy == "lowest_latency":
        eligible.sort(key=lambda g: (g["avg_latency_ms"], -g["health_score"], g["priority"], g["id"]))
    else:
        key_seed = routing_key or f"{model or 'default'}:{int(now_ts)}"
        eligible.sort(key=lambda g: (-_weighted_rank_key(g, key_seed), g["priority"], g["id"]))

    chain = eligible[:max_attempts]
    backoff_ms = build_backoff_schedule(
        len(chain),
        base_backoff_ms=base_backoff_ms,
        max_backoff_ms=max_backoff_ms,
        jitter_ratio=jitter_ratio,
        seed=routing_key or (model or "gw"),
    )
    return {
        "strategy": strategy,
        "selected": chain[0]["id"] if chain else None,
        "chain": chain,
        "backoff_ms": backoff_ms,
        "skipped": skipped,
        "available_count": len(eligible),
    }


def record_gateway_outcome(
    gateway: dict[str, Any],
    outcome: str,
    *,
    latency_ms: float | None = None,
    status_code: int | None = None,
    now_ts: float = 0.0,
    failure_threshold: int = 3,
    recovery_timeout_s: float = 30.0,
    half_open_successes: int = 2,
    error: str | None = None,
) -> dict[str, Any]:
    """Advance gateway health stats and circuit breaker state without mutating input."""
    if outcome not in {"success", "failure"}:
        raise ValueError("outcome must be 'success' or 'failure'")
    if failure_threshold < 1 or half_open_successes < 1:
        raise ValueError("thresholds must be >= 1")

    gw = dict(gateway)
    prev_state = _effective_state(gw, now_ts, recovery_timeout_s)
    success_count = max(0, int(gw.get("success_count", 0)))
    failure_count = max(0, int(gw.get("failure_count", 0)))
    consecutive_failures = max(0, int(gw.get("consecutive_failures", 0)))
    probe_successes = max(0, int(gw.get("half_open_successes", 0)))
    avg_latency = float(gw.get("avg_latency_ms", 250.0))
    if latency_ms is not None:
        if latency_ms < 0:
            raise ValueError("latency_ms must be >= 0")
        avg_latency = round(latency_ms if (success_count + failure_count) == 0 else (0.7 * avg_latency + 0.3 * latency_ms), 2)

    new_state = prev_state
    opened_at = gw.get("opened_at")
    if outcome == "success":
        success_count += 1
        consecutive_failures = 0
        if prev_state == "half_open":
            probe_successes += 1
            if probe_successes >= half_open_successes:
                new_state = "closed"
                probe_successes = 0
                opened_at = None
        else:
            new_state = "closed"
            opened_at = None
        last_error = None
    else:
        failure_count += 1
        trip_eligible = status_code is None or status_code in RETRYABLE_STATUS_CODES
        if trip_eligible:
            consecutive_failures += 1
            if prev_state == "half_open" or consecutive_failures >= failure_threshold:
                new_state = "open"
                opened_at = now_ts
                probe_successes = 0
        last_error = error or (f"http_{status_code}" if status_code is not None else "unknown_error")

    gw.update(
        {
            "circuit_state": new_state,
            "success_count": success_count,
            "failure_count": failure_count,
            "consecutive_failures": consecutive_failures,
            "half_open_successes": probe_successes,
            "avg_latency_ms": avg_latency,
            "opened_at": opened_at,
            "last_error": last_error,
            "transitioned": new_state != prev_state,
        }
    )
    gw["health_score"] = compute_health_score(gw, new_state)
    return gw


def execute_with_transport(
    chain: list[dict[str, Any]],
    payload: dict[str, Any],
    transport: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]],
    backoff_ms: list[float] | None = None,
) -> dict[str, Any]:
    """Execute a failover chain through a caller-provided transport callable."""
    attempts: list[dict[str, Any]] = []
    delays = backoff_ms or []
    for idx, gw in enumerate(chain):
        response = transport(gw, payload)
        ok = bool(response.get("ok"))
        status_code = response.get("status_code")
        retryable = (not ok) and (status_code is None or int(status_code) in RETRYABLE_STATUS_CODES)
        wait_ms = delays[idx] if (retryable and idx < len(delays) and idx + 1 < len(chain)) else 0.0
        attempts.append(
            {
                "gateway_id": gw["id"],
                "ok": ok,
                "status_code": status_code,
                "retryable": retryable,
                "wait_before_next_ms": wait_ms,
                "error": response.get("error"),
            }
        )
        if ok:
            return {
                "ok": True,
                "selected_gateway": gw["id"],
                "attempt_count": len(attempts),
                "total_backoff_ms": round(sum(a["wait_before_next_ms"] for a in attempts), 2),
                "attempts": attempts,
                "response": response,
            }
        if not retryable:
            return {
                "ok": False,
                "selected_gateway": gw["id"],
                "attempt_count": len(attempts),
                "total_backoff_ms": round(sum(a["wait_before_next_ms"] for a in attempts), 2),
                "attempts": attempts,
                "error": response.get("error", "non_retryable_error"),
            }
    return {
        "ok": False,
        "selected_gateway": None,
        "attempt_count": len(attempts),
        "total_backoff_ms": round(sum(a["wait_before_next_ms"] for a in attempts), 2),
        "attempts": attempts,
        "error": "all_gateways_failed" if attempts else "no_available_gateways",
    }


def simulate_failover(
    gateways: list[dict[str, Any]],
    simulated_outcomes: dict[str, dict[str, Any]],
    **plan_kwargs: Any,
) -> dict[str, Any]:
    """Plan a route and run it using a dictionary of simulated gateway responses."""
    plan = plan_route(gateways, **plan_kwargs)

    def _sim_transport(gw: dict[str, Any], _payload: dict[str, Any]) -> dict[str, Any]:
        return dict(simulated_outcomes.get(gw["id"], {"ok": False, "status_code": 503, "error": "unconfigured"}))

    trace = execute_with_transport(plan["chain"], {"model": plan_kwargs.get("model")}, _sim_transport, plan["backoff_ms"])
    trace["plan"] = plan
    return trace


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH/SuperAI tool calls with uniform structured responses."""
    args = arguments or {}
    try:
        if not isinstance(args, dict):
            return {"ok": False, "error": "arguments must be an object"}
        if tool_name == "plan_route":
            return {
                "ok": True,
                "result": plan_route(
                    args["gateways"],
                    strategy=args.get("strategy", "priority"),
                    model=args.get("model"),
                    now_ts=float(args.get("now_ts", 0.0)),
                    recovery_timeout_s=float(args.get("recovery_timeout_s", 30.0)),
                    max_attempts=int(args.get("max_attempts", 3)),
                    base_backoff_ms=float(args.get("base_backoff_ms", 250.0)),
                    max_backoff_ms=float(args.get("max_backoff_ms", 5000.0)),
                    jitter_ratio=float(args.get("jitter_ratio", 0.2)),
                    routing_key=str(args.get("routing_key", "")),
                ),
            }
        if tool_name == "record_gateway_outcome":
            return {
                "ok": True,
                "result": record_gateway_outcome(
                    args["gateway"],
                    args["outcome"],
                    latency_ms=args.get("latency_ms"),
                    status_code=args.get("status_code"),
                    now_ts=float(args.get("now_ts", 0.0)),
                    failure_threshold=int(args.get("failure_threshold", 3)),
                    recovery_timeout_s=float(args.get("recovery_timeout_s", 30.0)),
                    half_open_successes=int(args.get("half_open_successes", 2)),
                    error=args.get("error"),
                ),
            }
        if tool_name == "simulate_failover":
            return {
                "ok": True,
                "result": simulate_failover(
                    args["gateways"],
                    args["simulated_outcomes"],
                    strategy=args.get("strategy", "priority"),
                    model=args.get("model"),
                    max_attempts=int(args.get("max_attempts", 3)),
                    base_backoff_ms=float(args.get("base_backoff_ms", 200.0)),
                    max_backoff_ms=float(args.get("max_backoff_ms", 4000.0)),
                    jitter_ratio=float(args.get("jitter_ratio", 0.0)),
                    now_ts=float(args.get("now_ts", 0.0)),
                    recovery_timeout_s=float(args.get("recovery_timeout_s", 30.0)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI OpenAI Failover Gateway")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 2
    response = handle_tool(parsed.tool, args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
