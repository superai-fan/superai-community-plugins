"""Per-session token and dollar budget ledger with warning thresholds, hard stop gates, and runway forecast."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-cost-guard"

DEFAULT_PRICING: dict[str, dict[str, float]] = {
    "lite": {"input": 0.20, "output": 0.80, "cached": 0.02},
    "standard": {"input": 3.00, "output": 15.00, "cached": 0.30},
    "flagship": {"input": 10.00, "output": 30.00, "cached": 1.00},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "record_session_ledger",
        "description": "Compute cumulative session input/output/cached tokens, dollar spend, cache savings, and gate status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "budget_usd": {"type": "number", "default": 1.0},
                "warn_ratio": {"type": "number", "default": 0.75},
                "token_cap": {"type": "integer"},
                "pricing": {"type": "object"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "check_step_gate",
        "description": "Pre-flight check whether an estimated next step fits within remaining session dollar and token budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "next_step": {"type": "object"},
                "budget_usd": {"type": "number", "default": 1.0},
                "token_cap": {"type": "integer"},
                "pricing": {"type": "object"},
            },
            "required": ["events", "next_step"],
        },
    },
    {
        "name": "summarize_model_breakdown",
        "description": "Aggregate session token and dollar spend by model tier and step role.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "pricing": {"type": "object"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "forecast_session_runway",
        "description": "Estimate remaining affordable turns using recent burn-rate window averages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "budget_usd": {"type": "number", "default": 1.0},
                "window_size": {"type": "integer", "default": 5},
                "pricing": {"type": "object"},
            },
            "required": ["events"],
        },
    },
]


def _merge_pricing(custom: dict[str, Any] | None) -> dict[str, dict[str, float]]:
    table = {k: dict(v) for k, v in DEFAULT_PRICING.items()}
    if isinstance(custom, dict):
        for model, rates in custom.items():
            if isinstance(rates, dict):
                table[str(model)] = {
                    "input": max(0.0, float(rates.get("input", 3.0))),
                    "output": max(0.0, float(rates.get("output", 15.0))),
                    "cached": max(0.0, float(rates.get("cached", 0.3))),
                }
    return table


def _price_event(ev: dict[str, Any], pricing: dict[str, dict[str, float]]) -> dict[str, Any]:
    if not isinstance(ev, dict):
        raise ValueError("each event must be a JSON object")
    model = str(ev.get("model", "standard"))
    rates = pricing.get(model, pricing.get("standard", DEFAULT_PRICING["standard"]))
    in_tok = max(0, int(ev.get("input_tokens", 0)))
    out_tok = max(0, int(ev.get("output_tokens", 0)))
    cached_tok = max(0, min(in_tok, int(ev.get("cached_tokens", 0))))
    uncached_in = in_tok - cached_tok

    cost = (
        uncached_in * rates["input"]
        + cached_tok * rates["cached"]
        + out_tok * rates["output"]
    ) / 1_000_000.0
    no_cache_cost = (in_tok * rates["input"] + out_tok * rates["output"]) / 1_000_000.0
    saved = max(0.0, no_cache_cost - cost)
    return {
        "model": model,
        "role": str(ev.get("role", "assistant")),
        "input_tokens": in_tok,
        "uncached_input_tokens": uncached_in,
        "cached_tokens": cached_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "cost_usd": cost,
        "cache_saved_usd": saved,
    }


def record_session_ledger(
    events: list[dict[str, Any]],
    budget_usd: float = 1.0,
    warn_ratio: float = 0.75,
    token_cap: int | None = None,
    pricing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build cumulative session ledger and evaluate warning/hard-stop gates."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    cap_usd = max(0.0, float(budget_usd))
    warn_at = max(0.0, min(1.0, float(warn_ratio)))
    table = _merge_pricing(pricing)

    total_in = 0
    total_out = 0
    total_cached = 0
    total_cost = 0.0
    total_saved = 0.0
    running_rows: list[dict[str, Any]] = []

    for idx, raw in enumerate(events, start=1):
        rec = _price_event(raw, table)
        total_in += rec["input_tokens"]
        total_out += rec["output_tokens"]
        total_cached += rec["cached_tokens"]
        total_cost += rec["cost_usd"]
        total_saved += rec["cache_saved_usd"]
        running_rows.append({
            "step": idx,
            "model": rec["model"],
            "role": rec["role"],
            "step_tokens": rec["total_tokens"],
            "step_cost_usd": round(rec["cost_usd"], 6),
            "cumulative_cost_usd": round(total_cost, 6),
        })

    total_tokens = total_in + total_out
    burn_ratio = (total_cost / cap_usd) if cap_usd > 0 else (1.0 if total_cost > 0 else 0.0)
    token_exceeded = (token_cap is not None) and (total_tokens > int(token_cap))
    if total_cost >= cap_usd or token_exceeded:
        status = "hard_stop"
    elif burn_ratio >= warn_at:
        status = "warn"
    else:
        status = "ok"

    return {
        "plugin_id": PLUGIN_ID,
        "step_count": len(running_rows),
        "status": status,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "total_cached_tokens": total_cached,
        "total_tokens": total_tokens,
        "cache_hit_ratio": round(total_cached / max(1, total_in), 4) if total_in > 0 else 0.0,
        "total_cost_usd": round(total_cost, 6),
        "cache_saved_usd": round(total_saved, 6),
        "budget_usd": cap_usd,
        "remaining_usd": round(max(0.0, cap_usd - total_cost), 6),
        "burn_ratio": round(burn_ratio, 4),
        "ledger": running_rows,
    }


def check_step_gate(
    events: list[dict[str, Any]],
    next_step: dict[str, Any],
    budget_usd: float = 1.0,
    token_cap: int | None = None,
    pricing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Pre-flight check whether executing next_step breaches session limits."""
    ledger = record_session_ledger(events, budget_usd=budget_usd, token_cap=token_cap, pricing=pricing)
    table = _merge_pricing(pricing)
    est = _price_event(next_step, table)
    projected_cost = ledger["total_cost_usd"] + est["cost_usd"]
    projected_tokens = ledger["total_tokens"] + est["total_tokens"]

    blocked_reasons: list[str] = []
    if projected_cost > float(budget_usd):
        blocked_reasons.append("budget_usd_exceeded")
    if token_cap is not None and projected_tokens > int(token_cap):
        blocked_reasons.append("token_cap_exceeded")

    return {
        "plugin_id": PLUGIN_ID,
        "allowed": len(blocked_reasons) == 0,
        "blocked_reasons": blocked_reasons,
        "estimated_step_cost_usd": round(est["cost_usd"], 6),
        "projected_total_cost_usd": round(projected_cost, 6),
        "projected_total_tokens": projected_tokens,
        "budget_usd": float(budget_usd),
    }


def summarize_model_breakdown(
    events: list[dict[str, Any]],
    pricing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate spend and token shares grouped by model tier and role."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    table = _merge_pricing(pricing)
    by_model: dict[str, dict[str, Any]] = defaultdict(lambda: {"steps": 0, "tokens": 0, "cost_usd": 0.0})
    by_role: dict[str, dict[str, Any]] = defaultdict(lambda: {"steps": 0, "tokens": 0, "cost_usd": 0.0})
    total_cost = 0.0

    for raw in events:
        rec = _price_event(raw, table)
        total_cost += rec["cost_usd"]
        for bucket in (by_model[rec["model"]], by_role[rec["role"]]):
            bucket["steps"] += 1
            bucket["tokens"] += rec["total_tokens"]
            bucket["cost_usd"] += rec["cost_usd"]

    def _finalize(group: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        return {
            k: {
                "steps": v["steps"],
                "tokens": v["tokens"],
                "cost_usd": round(v["cost_usd"], 6),
                "share_pct": round((v["cost_usd"] / total_cost) * 100.0, 2) if total_cost > 0 else 0.0,
            }
            for k, v in sorted(group.items())
        }

    return {
        "plugin_id": PLUGIN_ID,
        "total_cost_usd": round(total_cost, 6),
        "by_model": _finalize(by_model),
        "by_role": _finalize(by_role),
    }


def forecast_session_runway(
    events: list[dict[str, Any]],
    budget_usd: float = 1.0,
    window_size: int = 5,
    pricing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Project remaining affordable steps from the trailing burn-rate window."""
    ledger = record_session_ledger(events, budget_usd=budget_usd, pricing=pricing)
    rows = ledger["ledger"]
    if not rows:
        return {
            "plugin_id": PLUGIN_ID,
            "remaining_usd": ledger["remaining_usd"],
            "avg_cost_per_step_usd": 0.0,
            "estimated_turns_remaining": None,
        }
    win = rows[-max(1, int(window_size)) :]
    avg_cost = sum(r["step_cost_usd"] for r in win) / len(win)
    remaining = ledger["remaining_usd"]
    turns = int(remaining / avg_cost) if avg_cost > 0 else None
    return {
        "plugin_id": PLUGIN_ID,
        "window_steps_used": len(win),
        "remaining_usd": remaining,
        "avg_cost_per_step_usd": round(avg_cost, 6),
        "estimated_turns_remaining": turns,
        "exhausted": remaining <= 0.0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "record_session_ledger":
        return record_session_ledger(
            events=args["events"],
            budget_usd=float(args.get("budget_usd", 1.0)),
            warn_ratio=float(args.get("warn_ratio", 0.75)),
            token_cap=int(args["token_cap"]) if args.get("token_cap") is not None else None,
            pricing=args.get("pricing"),
        )
    if name == "check_step_gate":
        return check_step_gate(
            events=args["events"],
            next_step=args["next_step"],
            budget_usd=float(args.get("budget_usd", 1.0)),
            token_cap=int(args["token_cap"]) if args.get("token_cap") is not None else None,
            pricing=args.get("pricing"),
        )
    if name == "summarize_model_breakdown":
        return summarize_model_breakdown(events=args["events"], pricing=args.get("pricing"))
    if name == "forecast_session_runway":
        return forecast_session_runway(
            events=args["events"],
            budget_usd=float(args.get("budget_usd", 1.0)),
            window_size=int(args.get("window_size", 5)),
            pricing=args.get("pricing"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Per-Session Token & Dollar Budget Ledger CLI")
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
