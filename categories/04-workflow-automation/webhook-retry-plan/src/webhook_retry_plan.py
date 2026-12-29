"""Pure-stdlib webhook delivery queue simulator, retry scheduler, and analytics planner."""

from __future__ import annotations

import argparse
import heapq
import json
import random
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-retry-plan"

_VALID_STRATEGIES = ("exponential", "linear")
_VALID_JITTER = ("none", "full", "equal")
_RETRYABLE_DEFAULT = {408, 425, 429, 500, 502, 503, 504}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_retry_schedule",
        "description": "Build a deterministic jittered retry schedule with optional DLQ cutoff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_attempts": {"type": "integer", "minimum": 1, "maximum": 25},
                "base_delay_sec": {"type": "number", "minimum": 0.1},
                "multiplier": {"type": "number", "minimum": 1},
                "max_delay_sec": {"type": "number", "minimum": 0.1},
                "strategy": {"type": "string", "enum": list(_VALID_STRATEGIES)},
                "jitter": {"type": "string", "enum": list(_VALID_JITTER)},
                "dlq_after_sec": {"type": "number", "minimum": 0},
                "seed": {"type": "integer"},
            },
            "required": ["max_attempts"],
        },
    },
    {
        "name": "simulate_delivery_queue",
        "description": "Simulate webhook delivery attempts with rate caps, ordering, and DLQ handling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deliveries": {"type": "array", "items": {"type": "object"}},
                "endpoint_rate_caps": {"type": "object"},
                "max_attempts": {"type": "integer", "minimum": 1},
                "base_delay_sec": {"type": "number", "minimum": 0.1},
                "multiplier": {"type": "number", "minimum": 1},
                "max_delay_sec": {"type": "number", "minimum": 0.1},
                "jitter": {"type": "string", "enum": list(_VALID_JITTER)},
                "preserve_order": {"type": "boolean"},
                "seed": {"type": "integer"},
            },
            "required": ["deliveries"],
        },
    },
    {
        "name": "estimate_queue_metrics",
        "description": "Compute expected delivery latency, DLQ drop rate, and required throughput.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events_per_sec": {"type": "number", "minimum": 0.01},
                "failure_prob": {"type": "number", "minimum": 0, "maximum": 1},
                "max_attempts": {"type": "integer", "minimum": 1},
                "base_delay_sec": {"type": "number", "minimum": 0},
                "multiplier": {"type": "number", "minimum": 1},
                "max_delay_sec": {"type": "number", "minimum": 0},
                "avg_request_latency_sec": {"type": "number", "minimum": 0},
            },
            "required": ["events_per_sec", "failure_prob", "max_attempts"],
        },
    },
    {
        "name": "audit_webhook_policy",
        "description": "Audit a webhook retry, DLQ, and rate-cap policy for anti-patterns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "plan_endpoint_tiers",
        "description": "Generate recommended realtime, standard, and bulk webhook delivery policies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expected_rps": {"type": "number", "minimum": 0.1},
            },
        },
    },
]


def _round(val: float, digits: int = 3) -> float:
    return round(float(val), digits)


def build_retry_schedule(
    max_attempts: int,
    base_delay_sec: float = 5.0,
    multiplier: float = 2.0,
    max_delay_sec: float = 3600.0,
    strategy: str = "exponential",
    jitter: str = "full",
    dlq_after_sec: float | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    """Generate a deterministic webhook retry schedule."""
    if not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or not (1 <= max_attempts <= 25):
        raise ValueError("max_attempts must be an integer between 1 and 25")
    if strategy not in _VALID_STRATEGIES:
        raise ValueError(f"strategy must be one of {_VALID_STRATEGIES}")
    if jitter not in _VALID_JITTER:
        raise ValueError(f"jitter must be one of {_VALID_JITTER}")
    if base_delay_sec <= 0 or max_delay_sec <= 0 or multiplier < 1.0:
        raise ValueError("invalid delay or multiplier parameters")

    rng = random.Random(seed)
    attempts: list[dict[str, Any]] = []
    elapsed = 0.0
    cutoff_triggered = False

    for att in range(1, max_attempts + 1):
        if att == 1:
            delay = 0.0
        else:
            retry_idx = att - 2
            raw = base_delay_sec * (multiplier ** retry_idx) if strategy == "exponential" else base_delay_sec * (retry_idx + 1)
            capped = min(raw, max_delay_sec)
            if jitter == "full":
                delay = rng.uniform(0.0, capped)
            elif jitter == "equal":
                delay = capped / 2.0 + rng.uniform(0.0, capped / 2.0)
            else:
                delay = capped

        if dlq_after_sec is not None and (elapsed + delay) > dlq_after_sec and att > 1:
            cutoff_triggered = True
            break
        elapsed += delay
        attempts.append({
            "attempt": att,
            "wait_before_sec": _round(delay),
            "scheduled_at_sec": _round(elapsed),
        })

    return {
        "strategy": strategy,
        "jitter": jitter,
        "requested_attempts": max_attempts,
        "attempt_count": len(attempts),
        "dlq_cutoff_triggered": cutoff_triggered,
        "total_window_sec": _round(elapsed),
        "schedule": attempts,
    }


def _compute_delay(retry_idx: int, base: float, mult: float, cap: float, jitter: str, rng: random.Random) -> float:
    raw = min(base * (mult ** retry_idx), cap)
    if jitter == "full":
        return rng.uniform(0.0, raw)
    if jitter == "equal":
        return raw / 2.0 + rng.uniform(0.0, raw / 2.0)
    return raw


def simulate_delivery_queue(
    deliveries: list[dict[str, Any]],
    endpoint_rate_caps: dict[str, float] | None = None,
    max_attempts: int = 4,
    base_delay_sec: float = 2.0,
    multiplier: float = 2.0,
    max_delay_sec: float = 60.0,
    jitter: str = "none",
    preserve_order: bool = False,
    seed: int | None = None,
) -> dict[str, Any]:
    """Simulate a webhook delivery queue with per-endpoint rate caps, ordering, and DLQ."""
    if not isinstance(deliveries, list) or not deliveries:
        raise ValueError("deliveries must be a non-empty list")
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")
    if jitter not in _VALID_JITTER:
        raise ValueError(f"jitter must be one of {_VALID_JITTER}")

    rng = random.Random(seed)
    caps = endpoint_rate_caps or {}
    endpoint_next_slot: dict[str, float] = {}
    endpoint_order_gate: dict[str, float] = {}
    endpoint_queues: dict[str, list[int]] = {}

    # Priority queue entries: (ready_time, seq_order, item_state)
    heap: list[tuple[float, int, dict[str, Any]]] = []
    for idx, raw in enumerate(deliveries):
        if not isinstance(raw, dict):
            raise ValueError(f"delivery[{idx}] must be an object")
        ep = str(raw.get("endpoint", "default"))
        did = str(raw.get("id") or f"evt_{idx + 1}")
        arrival = float(raw.get("created_at_sec", idx * 0.1))
        statuses = raw.get("responses", [200])
        if not isinstance(statuses, list) or not statuses:
            statuses = [200]
        state = {
            "id": did,
            "endpoint": ep,
            "created_at_sec": arrival,
            "responses": [int(code) for code in statuses],
            "attempt": 0,
            "seq": idx,
            "history": [],
        }
        endpoint_queues.setdefault(ep, []).append(idx)
        heapq.heappush(heap, (arrival, idx, state))

    delivered: list[dict[str, Any]] = []
    dlq: list[dict[str, Any]] = []
    total_attempts = 0
    order_delays = 0

    while heap:
        ready_t, seq, st = heapq.heappop(heap)
        ep = st["endpoint"]
        send_t = ready_t

        if preserve_order:
            head_seq = endpoint_queues[ep][0]
            if seq != head_seq:
                gate_t = endpoint_order_gate.get(ep, send_t)
                new_t = max(send_t, gate_t + 0.001)
                order_delays += 1
                heapq.heappush(heap, (new_t, seq, st))
                continue
            if ep in endpoint_order_gate and send_t < endpoint_order_gate[ep]:
                send_t = endpoint_order_gate[ep]
                order_delays += 1

        cap_rps = float(caps.get(ep, 0.0) or 0.0)
        if cap_rps > 0:
            min_gap = 1.0 / cap_rps
            nxt = endpoint_next_slot.get(ep, 0.0)
            if send_t < nxt:
                send_t = nxt
            endpoint_next_slot[ep] = send_t + min_gap

        st["attempt"] += 1
        total_attempts += 1
        idx_code = min(st["attempt"] - 1, len(st["responses"]) - 1)
        code = st["responses"][idx_code]
        st["history"].append({"attempt": st["attempt"], "at_sec": _round(send_t), "status_code": code})

        if 200 <= code < 300:
            if preserve_order:
                endpoint_order_gate[ep] = send_t
                endpoint_queues[ep].pop(0)
            delivered.append({
                "id": st["id"],
                "endpoint": ep,
                "attempts": st["attempt"],
                "delivered_at_sec": _round(send_t),
                "latency_sec": _round(max(0.0, send_t - st["created_at_sec"])),
                "history": st["history"],
            })
            continue

        retryable = code in _RETRYABLE_DEFAULT
        if not retryable or st["attempt"] >= max_attempts:
            if preserve_order:
                endpoint_order_gate[ep] = send_t
                endpoint_queues[ep].pop(0)
            reason = "non_retryable_status" if not retryable else "max_attempts_exhausted"
            dlq.append({
                "id": st["id"],
                "endpoint": ep,
                "attempts": st["attempt"],
                "last_status": code,
                "failed_at_sec": _round(send_t),
                "reason": reason,
                "history": st["history"],
            })
            continue

        delay = _compute_delay(st["attempt"] - 1, base_delay_sec, multiplier, max_delay_sec, jitter, rng)
        if preserve_order:
            endpoint_order_gate[ep] = send_t + delay
        heapq.heappush(heap, (send_t + delay, seq, st))

    latencies = [d["latency_sec"] for d in delivered]
    avg_lat = sum(latencies) / len(latencies) if latencies else 0.0
    total = len(deliveries)
    return {
        "total_deliveries": total,
        "delivered_count": len(delivered),
        "dlq_count": len(dlq),
        "drop_rate": _round(len(dlq) / total, 4),
        "total_attempts": total_attempts,
        "attempt_amplification": _round(total_attempts / total, 4),
        "order_delayed_events": order_delays,
        "avg_delivery_latency_sec": _round(avg_lat),
        "delivered": delivered,
        "dlq": dlq,
    }


def estimate_queue_metrics(
    events_per_sec: float,
    failure_prob: float,
    max_attempts: int,
    base_delay_sec: float = 5.0,
    multiplier: float = 2.0,
    max_delay_sec: float = 600.0,
    avg_request_latency_sec: float = 0.25,
) -> dict[str, Any]:
    """Analytically estimate delivery latency, DLQ drop rate, and required throughput."""
    if events_per_sec <= 0:
        raise ValueError("events_per_sec must be > 0")
    if not (0.0 <= failure_prob <= 1.0):
        raise ValueError("failure_prob must be between 0 and 1")
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")

    expected_attempts = sum(failure_prob ** k for k in range(max_attempts))
    drop_prob = failure_prob ** max_attempts
    success_prob = 1.0 - drop_prob
    required_rps = events_per_sec * expected_attempts
    dlq_rps = events_per_sec * drop_prob

    # Expected time to deliver conditioned on eventual success.
    weighted_delay = 0.0
    cum_delay = 0.0
    for k in range(max_attempts):
        if k > 0:
            cum_delay += min(base_delay_sec * (multiplier ** (k - 1)), max_delay_sec)
        p_succeed_at_k = (failure_prob ** k) * (1.0 - failure_prob)
        weighted_delay += p_succeed_at_k * (cum_delay + (k + 1) * avg_request_latency_sec)
    exp_latency = (weighted_delay / success_prob) if success_prob > 0 else 0.0

    return {
        "events_per_sec": _round(events_per_sec),
        "failure_prob": _round(failure_prob, 4),
        "max_attempts": max_attempts,
        "expected_attempts_per_event": _round(expected_attempts, 4),
        "required_worker_rps": _round(required_rps),
        "expected_dlq_drop_rate": _round(drop_prob, 6),
        "expected_dlq_per_sec": _round(dlq_rps, 4),
        "expected_success_latency_sec": _round(exp_latency),
        "retry_window_sec": _round(cum_delay),
    }


def audit_webhook_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit a webhook retry, DLQ, and rate-cap policy for common anti-patterns."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")

    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "code": code, "message": message})

    max_att = int(policy.get("max_attempts", 0))
    jitter = str(policy.get("jitter", "none")).lower()
    retry_codes = set(int(c) for c in policy.get("retry_statuses", list(_RETRYABLE_DEFAULT)))
    dlq_enabled = bool(policy.get("dlq_enabled", False))
    rate_cap = policy.get("endpoint_rate_cap_rps")
    sign_header = bool(policy.get("signature_header", False))
    idempotency_key = bool(policy.get("idempotency_key", False))

    if max_att < 1:
        add("high", "invalid_max_attempts", "max_attempts must be >= 1.")
    elif max_att > 12:
        add("medium", "excessive_max_attempts", "max_attempts > 12 may pile up stale deliveries.")
    if max_att > 1 and jitter == "none":
        add("medium", "missing_jitter", "Enable full or equal jitter to spread webhook retries.")
    non_retry_4xx = sorted(c for c in retry_codes if 400 <= c < 500 and c not in (408, 425, 429))
    if non_retry_4xx:
        add("high", "retrying_permanent_4xx", f"Permanent client errors {non_retry_4xx} should not be retried.")
    if not dlq_enabled:
        add("high", "missing_dlq", "Enable a dead-letter queue so failed webhooks can be inspected and replayed.")
    if rate_cap is None or float(rate_cap) <= 0:
        add("medium", "missing_endpoint_rate_cap", "Set per-endpoint rate caps to avoid overwhelming customer receivers.")
    if not sign_header:
        add("low", "missing_signature_header", "Include HMAC signature headers for receiver authenticity checks.")
    if not idempotency_key:
        add("medium", "missing_idempotency_key", "Attach an event idempotency ID so receivers can deduplicate retries.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "verdict": verdict,
        "finding_count": len(findings),
        "findings": findings,
    }


def plan_endpoint_tiers(expected_rps: float = 10.0) -> dict[str, Any]:
    """Produce recommended realtime, standard, and bulk webhook tier policies."""
    if expected_rps <= 0:
        raise ValueError("expected_rps must be > 0")
    return {
        "expected_rps": _round(expected_rps),
        "tiers": {
            "realtime": {
                "max_attempts": 5,
                "base_delay_sec": 2,
                "multiplier": 2.0,
                "max_delay_sec": 60,
                "jitter": "full",
                "dlq_after_sec": 300,
                "endpoint_rate_cap_rps": max(10, round(expected_rps * 1.5)),
                "preserve_order": True,
            },
            "standard": {
                "max_attempts": 7,
                "base_delay_sec": 10,
                "multiplier": 2.5,
                "max_delay_sec": 900,
                "jitter": "full",
                "dlq_after_sec": 7200,
                "endpoint_rate_cap_rps": max(5, round(expected_rps)),
                "preserve_order": False,
            },
            "bulk": {
                "max_attempts": 4,
                "base_delay_sec": 30,
                "multiplier": 3.0,
                "max_delay_sec": 1800,
                "jitter": "equal",
                "dlq_after_sec": 14400,
                "endpoint_rate_cap_rps": max(2, round(expected_rps * 0.5)),
                "preserve_order": False,
            },
        },
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_retry_schedule":
            result = build_retry_schedule(
                max_attempts=int(args["max_attempts"]),
                base_delay_sec=float(args.get("base_delay_sec", 5.0)),
                multiplier=float(args.get("multiplier", 2.0)),
                max_delay_sec=float(args.get("max_delay_sec", 3600.0)),
                strategy=str(args.get("strategy", "exponential")),
                jitter=str(args.get("jitter", "full")),
                dlq_after_sec=float(args["dlq_after_sec"]) if args.get("dlq_after_sec") is not None else None,
                seed=int(args["seed"]) if args.get("seed") is not None else None,
            )
        elif tool_name == "simulate_delivery_queue":
            result = simulate_delivery_queue(
                deliveries=args["deliveries"],
                endpoint_rate_caps=args.get("endpoint_rate_caps"),
                max_attempts=int(args.get("max_attempts", 4)),
                base_delay_sec=float(args.get("base_delay_sec", 2.0)),
                multiplier=float(args.get("multiplier", 2.0)),
                max_delay_sec=float(args.get("max_delay_sec", 60.0)),
                jitter=str(args.get("jitter", "none")),
                preserve_order=bool(args.get("preserve_order", False)),
                seed=int(args["seed"]) if args.get("seed") is not None else None,
            )
        elif tool_name == "estimate_queue_metrics":
            result = estimate_queue_metrics(
                events_per_sec=float(args["events_per_sec"]),
                failure_prob=float(args["failure_prob"]),
                max_attempts=int(args["max_attempts"]),
                base_delay_sec=float(args.get("base_delay_sec", 5.0)),
                multiplier=float(args.get("multiplier", 2.0)),
                max_delay_sec=float(args.get("max_delay_sec", 600.0)),
                avg_request_latency_sec=float(args.get("avg_request_latency_sec", 0.25)),
            )
        elif tool_name == "audit_webhook_policy":
            result = audit_webhook_policy(args["policy"])
        elif tool_name == "plan_endpoint_tiers":
            result = plan_endpoint_tiers(float(args.get("expected_rps", 10.0)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Webhook retry and delivery queue planner")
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
