"""Budget Circuit Guard — pure-Python 3.12 stdlib budget breaker & burn-rate forecaster."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-budget-circuit-guard"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_budget_state",
        "description": "Evaluate daily, monthly, and per-tenant spend against budget limits to determine circuit-breaker state and downgrade advice.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "daily_spend": {"type": "number", "minimum": 0, "default": 0},
                "daily_limit": {"type": "number", "minimum": 0},
                "monthly_spend": {"type": "number", "minimum": 0, "default": 0},
                "monthly_limit": {"type": "number", "minimum": 0},
                "tenant_spend": {"type": "number", "minimum": 0, "default": 0},
                "tenant_limit": {"type": "number", "minimum": 0},
                "warn_ratio": {"type": "number", "minimum": 0.1, "maximum": 0.99, "default": 0.7},
                "throttle_ratio": {"type": "number", "minimum": 0.2, "maximum": 1.0, "default": 0.9},
                "hard_ratio": {"type": "number", "minimum": 0.5, "maximum": 2.0, "default": 1.0},
                "current_tier": {"type": "string", "default": "frontier"},
                "downgrade_ladder": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "forecast_burn_rate",
        "description": "Forecast end-of-period spend, projected overage, and estimated time-to-exhaustion from spend history or elapsed window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "budget_limit": {"type": "number", "minimum": 0},
                "spent_so_far": {"type": "number", "minimum": 0},
                "elapsed_hours": {"type": "number", "minimum": 0},
                "period_hours": {"type": "number", "minimum": 1, "default": 720},
                "recent_hourly_spend": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["budget_limit", "spent_so_far", "elapsed_hours"],
        },
    },
    {
        "name": "simulate_tenant_guard",
        "description": "Replay a stream of tenant spend events under budget circuit-breaker rules and return gating decisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenant_limits": {"type": "object"},
                "events": {"type": "array", "items": {"type": "object"}},
                "warn_ratio": {"type": "number", "default": 0.7},
                "throttle_ratio": {"type": "number", "default": 0.9},
                "hard_ratio": {"type": "number", "default": 1.0},
            },
            "required": ["tenant_limits", "events"],
        },
    },
]

_STATE_RANK = {"CLOSED": 0, "WARN": 1, "THROTTLE": 2, "OPEN": 3}
_DEFAULT_LADDER = ["frontier", "balanced", "mini", "cached_only"]


def _num(value: Any, name: str, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not math.isfinite(value) or value < minimum:
        raise ValueError(f"{name} must be finite and >= {minimum}")
    return float(value)


def _validate_thresholds(warn_r: float, throttle_r: float, hard_r: float) -> None:
    if not (0 < warn_r <= throttle_r <= hard_r):
        raise ValueError("Thresholds must satisfy 0 < warn_ratio <= throttle_ratio <= hard_ratio")


def _classify_ratio(ratio: float, warn_r: float, throttle_r: float, hard_r: float) -> str:
    if ratio >= hard_r:
        return "OPEN"
    if ratio >= throttle_r:
        return "THROTTLE"
    if ratio >= warn_r:
        return "WARN"
    return "CLOSED"


def _pick_downgrade(state: str, current_tier: str, ladder: list[str]) -> tuple[str, str]:
    clean = [str(x) for x in ladder if str(x).strip()] or list(_DEFAULT_LADDER)
    idx = clean.index(current_tier) if current_tier in clean else 0
    if state == "CLOSED":
        return current_tier, "Keep current model tier; budget utilization is healthy."
    if state == "WARN":
        nxt = clean[min(idx + 1, len(clean) - 1)]
        return nxt, "Soft warning: shift non-critical traffic to the next lower tier and enable prompt caching."
    if state == "THROTTLE":
        nxt = clean[min(idx + 2, len(clean) - 1)]
        return nxt, "Throttle active: rate-limit burst traffic and downgrade most requests."
    return "blocked", "Circuit OPEN: halt billable calls until budget reset or limit override."


def _evaluate_budget_state(args: dict[str, Any]) -> dict[str, Any]:
    warn_r = _num(args.get("warn_ratio", 0.7), "warn_ratio", 0.01)
    throttle_r = _num(args.get("throttle_ratio", 0.9), "throttle_ratio", 0.01)
    hard_r = _num(args.get("hard_ratio", 1.0), "hard_ratio", 0.01)
    _validate_thresholds(warn_r, throttle_r, hard_r)

    scopes = []
    for scope_name, spend_key, limit_key in (
        ("daily", "daily_spend", "daily_limit"),
        ("monthly", "monthly_spend", "monthly_limit"),
        ("tenant", "tenant_spend", "tenant_limit"),
    ):
        if limit_key not in args or args[limit_key] is None:
            continue
        limit = _num(args[limit_key], limit_key, 0.0)
        spend = _num(args.get(spend_key, 0.0), spend_key, 0.0)
        ratio = (spend / limit) if limit > 0 else (999.0 if spend > 0 else 0.0)
        state = _classify_ratio(ratio, warn_r, throttle_r, hard_r)
        scopes.append(
            {
                "scope": scope_name,
                "spend": round(spend, 6),
                "limit": round(limit, 6),
                "remaining": round(max(0.0, limit - spend), 6),
                "utilization_pct": round(ratio * 100.0, 2),
                "state": state,
            }
        )

    if not scopes:
        raise ValueError("Provide at least one budget limit (daily_limit, monthly_limit, or tenant_limit)")

    worst = max(scopes, key=lambda s: (_STATE_RANK[s["state"]], s["utilization_pct"]))
    current_tier = str(args.get("current_tier") or "frontier")
    ladder = args.get("downgrade_ladder") if isinstance(args.get("downgrade_ladder"), list) else _DEFAULT_LADDER
    rec_tier, action = _pick_downgrade(worst["state"], current_tier, ladder)

    return {
        "state": worst["state"],
        "trigger_scope": worst["scope"],
        "allow_request": worst["state"] != "OPEN",
        "throttle_factor": 0.25 if worst["state"] == "THROTTLE" else (0.0 if worst["state"] == "OPEN" else 1.0),
        "recommended_tier": rec_tier,
        "action": action,
        "scopes": scopes,
    }


def _forecast_burn_rate(args: dict[str, Any]) -> dict[str, Any]:
    limit = _num(args.get("budget_limit"), "budget_limit", 0.0)
    spent = _num(args.get("spent_so_far"), "spent_so_far", 0.0)
    elapsed = _num(args.get("elapsed_hours"), "elapsed_hours", 0.0)
    period = _num(args.get("period_hours", 720.0), "period_hours", 1.0)
    recent_raw = args.get("recent_hourly_spend")

    avg_rate = (spent / elapsed) if elapsed > 0 else 0.0
    if isinstance(recent_raw, list) and recent_raw:
        recent_vals = [_num(v, "recent_hourly_spend", 0.0) for v in recent_raw]
        recent_rate = sum(recent_vals) / len(recent_vals)
        effective_rate = 0.65 * recent_rate + 0.35 * avg_rate if elapsed > 0 else recent_rate
        method = "weighted_recent_and_average"
    else:
        recent_rate = avg_rate
        effective_rate = avg_rate
        method = "linear_average"

    remaining_hours = max(0.0, period - elapsed)
    projected_total = spent + effective_rate * remaining_hours
    remaining_budget = max(0.0, limit - spent)
    hours_to_exhaustion = (remaining_budget / effective_rate) if effective_rate > 0 else None
    projected_overage = max(0.0, projected_total - limit)
    if spent >= limit:
        risk = "exhausted"
    elif projected_total > limit:
        risk = "high"
    elif limit > 0 and projected_total >= limit * 0.85:
        risk = "medium"
    else:
        risk = "low"

    return {
        "method": method,
        "avg_hourly_burn": round(avg_rate, 6),
        "recent_hourly_burn": round(recent_rate, 6),
        "effective_hourly_burn": round(effective_rate, 6),
        "projected_period_total": round(projected_total, 6),
        "projected_overage": round(projected_overage, 6),
        "hours_to_exhaustion": round(hours_to_exhaustion, 2) if hours_to_exhaustion is not None else None,
        "risk_level": risk,
    }


def _simulate_tenant_guard(args: dict[str, Any]) -> dict[str, Any]:
    limits_raw = args.get("tenant_limits")
    events = args.get("events")
    if not isinstance(limits_raw, dict) or not limits_raw:
        raise ValueError("'tenant_limits' must be a non-empty mapping of tenant -> limit")
    if not isinstance(events, list):
        raise ValueError("'events' must be a list of objects")

    warn_r = _num(args.get("warn_ratio", 0.7), "warn_ratio", 0.01)
    throttle_r = _num(args.get("throttle_ratio", 0.9), "throttle_ratio", 0.01)
    hard_r = _num(args.get("hard_ratio", 1.0), "hard_ratio", 0.01)
    _validate_thresholds(warn_r, throttle_r, hard_r)

    limits = {str(k): _num(v, f"tenant_limits.{k}", 0.0) for k, v in limits_raw.items()}
    spent: dict[str, float] = {k: 0.0 for k in limits}
    decisions = []
    counts = {"ALLOW": 0, "WARN": 0, "THROTTLE": 0, "BLOCK": 0}

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"Event at index {idx} must be an object")
        tenant = str(ev.get("tenant") or "").strip()
        if tenant not in limits:
            raise ValueError(f"Unknown tenant {tenant!r} at index {idx}")
        cost = _num(ev.get("cost", 0.0), f"events[{idx}].cost", 0.0)
        limit = limits[tenant]
        cur_ratio = (spent[tenant] / limit) if limit > 0 else (999.0 if spent[tenant] > 0 else 0.0)
        state = _classify_ratio(cur_ratio, warn_r, throttle_r, hard_r)

        if state == "OPEN" or (limit > 0 and spent[tenant] + cost > limit * hard_r):
            decision = "BLOCK"
            next_state = "OPEN"
        else:
            spent[tenant] += cost
            new_ratio = (spent[tenant] / limit) if limit > 0 else 0.0
            next_state = _classify_ratio(new_ratio, warn_r, throttle_r, hard_r)
            if next_state == "THROTTLE":
                decision = "THROTTLE"
            elif next_state == "WARN":
                decision = "WARN"
            else:
                decision = "ALLOW"
        counts[decision] += 1
        decisions.append(
            {
                "index": idx,
                "tenant": tenant,
                "requested_cost": round(cost, 6),
                "decision": decision,
                "state": next_state,
                "tenant_spend_after": round(spent[tenant], 6),
                "utilization_pct": round((spent[tenant] / limit * 100.0) if limit > 0 else 0.0, 2),
            }
        )

    return {"summary": counts, "final_spend": {k: round(v, 6) for k, v in spent.items()}, "decisions": decisions}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "evaluate_budget_state":
            return {"ok": True, "result": _evaluate_budget_state(args)}
        if tool_name == "forecast_burn_rate":
            return {"ok": True, "result": _forecast_burn_rate(args)}
        if tool_name == "simulate_tenant_guard":
            return {"ok": True, "result": _simulate_tenant_guard(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name!r}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Budget Circuit Guard CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        parsed = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 2
    res = handle_tool(args.tool, parsed)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
