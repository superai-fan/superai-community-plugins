"""Dual RPM + TPM token-bucket and sliding-window rate limiter with tenant quotas and fairness metrics.

Pure Python 3.12 stdlib implementation using stateless state transitions.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-rate-limit-governor"
WINDOW_SECONDS = 60.0
VALID_MODES = frozenset({"token_bucket", "sliding_window", "dual"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_and_consume",
        "description": "Evaluate RPM and TPM quotas for a tenant request and return updated limiter state plus retry_after_s.",
        "inputSchema": {
            "type": "object",
            "required": ["tenant_id", "tokens", "quota"],
            "properties": {
                "tenant_id": {"type": "string"},
                "tokens": {"type": "integer", "minimum": 0},
                "quota": {"type": "object"},
                "state": {"type": "object"},
                "now_ts": {"type": "number", "default": 0.0},
                "mode": {"type": "string", "enum": ["token_bucket", "sliding_window", "dual"], "default": "dual"},
            },
        },
    },
    {
        "name": "simulate_traffic",
        "description": "Simulate a sequence of tenant requests against shared quotas and compute fairness metrics.",
        "inputSchema": {
            "type": "object",
            "required": ["requests", "quotas"],
            "properties": {
                "requests": {"type": "array", "items": {"type": "object"}},
                "quotas": {"type": "object"},
                "default_quota": {"type": "object"},
                "mode": {"type": "string", "enum": ["token_bucket", "sliding_window", "dual"], "default": "dual"},
            },
        },
    },
    {
        "name": "compute_fairness",
        "description": "Compute Jain's fairness index and normalized share metrics from tenant usage totals.",
        "inputSchema": {
            "type": "object",
            "required": ["usage_by_tenant"],
            "properties": {
                "usage_by_tenant": {"type": "object"},
                "quotas": {"type": "object"},
            },
        },
    },
]


def _parse_quota(quota: dict[str, Any]) -> tuple[float, float, float]:
    rpm = float(quota.get("rpm", 60))
    tpm = float(quota.get("tpm", 60000))
    burst = float(quota.get("burst_multiplier", 1.0))
    if rpm <= 0 or tpm <= 0:
        raise ValueError("quota rpm and tpm must be > 0")
    if burst < 1.0:
        raise ValueError("burst_multiplier must be >= 1.0")
    return rpm, tpm, burst


def _refill_bucket(bucket: dict[str, Any], rpm: float, tpm: float, burst: float, now_ts: float) -> tuple[float, float, float, float]:
    req_cap = rpm * burst
    tok_cap = tpm * burst
    last_ts = float(bucket.get("last_ts", now_ts))
    elapsed = max(0.0, now_ts - last_ts)
    req_tokens = min(req_cap, float(bucket.get("req_tokens", req_cap)) + elapsed * (rpm / WINDOW_SECONDS))
    tok_tokens = min(tok_cap, float(bucket.get("tok_tokens", tok_cap)) + elapsed * (tpm / WINDOW_SECONDS))
    return req_tokens, tok_tokens, req_cap, tok_cap


def _prune_window(events: list[dict[str, Any]], now_ts: float) -> list[dict[str, Any]]:
    cutoff = now_ts - WINDOW_SECONDS
    return [e for e in events if float(e.get("ts", 0.0)) > cutoff]


def _window_retry_after(events: list[dict[str, Any]], needed: float, limit: float, now_ts: float, field: str) -> float:
    if needed > limit:
        return WINDOW_SECONDS
    ordered = sorted(events, key=lambda e: float(e.get("ts", 0.0)))
    current = sum(float(e.get(field, 0.0)) for e in ordered)
    for ev in ordered:
        current -= float(ev.get(field, 0.0))
        if current + needed <= limit:
            expire_at = float(ev.get("ts", 0.0)) + WINDOW_SECONDS
            return max(0.0, expire_at - now_ts)
    return WINDOW_SECONDS


def check_and_consume(
    tenant_id: str,
    tokens: int,
    quota: dict[str, Any],
    *,
    state: dict[str, Any] | None = None,
    now_ts: float = 0.0,
    mode: str = "dual",
) -> dict[str, Any]:
    """Check RPM and TPM limits for a single tenant request without mutating input state."""
    tid = str(tenant_id).strip()
    if not tid:
        raise ValueError("tenant_id must be non-empty")
    tok_cost = int(tokens)
    if tok_cost < 0:
        raise ValueError("tokens must be >= 0")
    if mode not in VALID_MODES:
        raise ValueError(f"Unsupported mode: {mode!r}")

    rpm, tpm, burst = _parse_quota(quota)
    all_state = {k: dict(v) for k, v in (state or {}).items()}
    t_state = all_state.get(tid, {})

    req_tokens, tok_tokens, req_cap, tok_cap = _refill_bucket(
        t_state.get("bucket", {}), rpm, tpm, burst, now_ts
    )
    win_events = _prune_window(list(t_state.get("window", [])), now_ts)
    win_rpm_used = float(len(win_events))
    win_tpm_used = sum(float(e.get("tokens", 0.0)) for e in win_events)

    reasons: list[str] = []
    retry_candidates: list[float] = [0.0]

    if mode in {"token_bucket", "dual"}:
        if req_tokens < 1.0:
            reasons.append("bucket_rpm_exceeded")
            retry_candidates.append(((1.0 - req_tokens) / rpm) * WINDOW_SECONDS)
        if tok_tokens < tok_cost:
            reasons.append("bucket_tpm_exceeded")
            if tok_cost > tok_cap:
                retry_candidates.append(WINDOW_SECONDS)
            else:
                retry_candidates.append(((tok_cost - tok_tokens) / tpm) * WINDOW_SECONDS)

    if mode in {"sliding_window", "dual"}:
        if win_rpm_used + 1.0 > rpm * burst:
            reasons.append("window_rpm_exceeded")
            retry_candidates.append(_window_retry_after(win_events, 1.0, rpm * burst, now_ts, "req"))
        if win_tpm_used + tok_cost > tpm * burst:
            reasons.append("window_tpm_exceeded")
            retry_candidates.append(_window_retry_after(win_events, float(tok_cost), tpm * burst, now_ts, "tokens"))

    allowed = len(reasons) == 0
    retry_after = round(max(retry_candidates), 3) if not allowed else 0.0

    if allowed:
        req_tokens -= 1.0
        tok_tokens -= float(tok_cost)
        win_events.append({"ts": now_ts, "req": 1, "tokens": tok_cost})
        win_rpm_used += 1.0
        win_tpm_used += float(tok_cost)

    all_state[tid] = {
        "bucket": {
            "req_tokens": round(req_tokens, 4),
            "tok_tokens": round(tok_tokens, 4),
            "last_ts": now_ts,
        },
        "window": win_events,
    }

    rem_rpm_bucket = max(0.0, req_tokens)
    rem_rpm_win = max(0.0, rpm * burst - win_rpm_used)
    rem_tpm_bucket = max(0.0, tok_tokens)
    rem_tpm_win = max(0.0, tpm * burst - win_tpm_used)

    if mode == "token_bucket":
        rem_rpm, rem_tpm = rem_rpm_bucket, rem_tpm_bucket
    elif mode == "sliding_window":
        rem_rpm, rem_tpm = rem_rpm_win, rem_tpm_win
    else:
        rem_rpm, rem_tpm = min(rem_rpm_bucket, rem_rpm_win), min(rem_tpm_bucket, rem_tpm_win)

    return {
        "tenant_id": tid,
        "allowed": allowed,
        "mode": mode,
        "retry_after_s": retry_after,
        "reasons": reasons,
        "remaining_rpm": round(rem_rpm, 2),
        "remaining_tpm": round(rem_tpm, 2),
        "state": all_state,
    }


def compute_fairness(usage_by_tenant: dict[str, float], quotas: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute Jain's fairness index across tenant usage or quota-normalized utilization."""
    if not isinstance(usage_by_tenant, dict) or not usage_by_tenant:
        raise ValueError("usage_by_tenant must be a non-empty object")
    values: list[float] = []
    normalized: dict[str, float] = {}
    for tid, raw_val in sorted(usage_by_tenant.items()):
        val = max(0.0, float(raw_val))
        denom = 1.0
        if quotas and tid in quotas and isinstance(quotas[tid], dict):
            denom = max(1.0, float(quotas[tid].get("tpm", quotas[tid].get("rpm", 1.0))))
        ratio = val / denom
        values.append(ratio)
        normalized[tid] = round(ratio, 4)

    total = sum(values)
    sq_total = sum(v * v for v in values)
    n = len(values)
    jain = 1.0 if sq_total == 0 else (total * total) / (n * sq_total)
    mean_v = total / n
    variance = sum((v - mean_v) ** 2 for v in values) / n
    return {
        "tenant_count": n,
        "jain_index": round(jain, 4),
        "stddev_utilization": round(math.sqrt(variance), 4),
        "normalized_utilization": normalized,
        "total_usage": round(sum(max(0.0, float(v)) for v in usage_by_tenant.values()), 2),
    }


def simulate_traffic(
    requests: list[dict[str, Any]],
    quotas: dict[str, dict[str, Any]],
    *,
    default_quota: dict[str, Any] | None = None,
    mode: str = "dual",
) -> dict[str, Any]:
    """Replay a request sequence and report admissions, throttles, and fairness."""
    if not isinstance(requests, list) or not requests:
        raise ValueError("requests must be a non-empty list")
    fallback_q = default_quota or {"rpm": 60, "tpm": 60000, "burst_multiplier": 1.0}
    state: dict[str, Any] = {}
    decisions: list[dict[str, Any]] = []
    admitted_tokens: dict[str, float] = {}
    throttled_counts: dict[str, int] = {}

    for req in requests:
        tid = str(req["tenant_id"])
        tok = int(req.get("tokens", 0))
        ts = float(req.get("ts", 0.0))
        quota = quotas.get(tid, fallback_q)
        out = check_and_consume(tid, tok, quota, state=state, now_ts=ts, mode=mode)
        state = out["state"]
        admitted_tokens.setdefault(tid, 0.0)
        throttled_counts.setdefault(tid, 0)
        if out["allowed"]:
            admitted_tokens[tid] += tok
        else:
            throttled_counts[tid] += 1
        decisions.append(
            {
                "tenant_id": tid,
                "ts": ts,
                "tokens": tok,
                "allowed": out["allowed"],
                "retry_after_s": out["retry_after_s"],
                "reasons": out["reasons"],
            }
        )

    allowed_cnt = sum(1 for d in decisions if d["allowed"])
    max_retry = max((d["retry_after_s"] for d in decisions), default=0.0)
    fairness = compute_fairness(admitted_tokens, quotas=quotas)
    return {
        "total_requests": len(decisions),
        "allowed_count": allowed_cnt,
        "throttled_count": len(decisions) - allowed_cnt,
        "max_retry_after_s": max_retry,
        "admitted_tokens_by_tenant": admitted_tokens,
        "throttled_by_tenant": throttled_counts,
        "fairness": fairness,
        "decisions": decisions,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH/SuperAI tool calls."""
    args = arguments or {}
    try:
        if not isinstance(args, dict):
            return {"ok": False, "error": "arguments must be an object"}
        if tool_name == "check_and_consume":
            return {
                "ok": True,
                "result": check_and_consume(
                    str(args["tenant_id"]),
                    int(args["tokens"]),
                    args["quota"],
                    state=args.get("state"),
                    now_ts=float(args.get("now_ts", 0.0)),
                    mode=str(args.get("mode", "dual")),
                ),
            }
        if tool_name == "simulate_traffic":
            return {
                "ok": True,
                "result": simulate_traffic(
                    args["requests"],
                    args["quotas"],
                    default_quota=args.get("default_quota"),
                    mode=str(args.get("mode", "dual")),
                ),
            }
        if tool_name == "compute_fairness":
            return {
                "ok": True,
                "result": compute_fairness(args["usage_by_tenant"], quotas=args.get("quotas")),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Rate Limit Governor")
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
