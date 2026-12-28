"""Pure-stdlib scenario-based LLM workload budget and P50/P95 spend forecaster."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-llm-cost-forecaster"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "forecast_monthly_spend",
        "description": "Project multi-month P50/P95 LLM spend with growth curves and cache-read mixes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_requests": {"type": "number"},
                "avg_input_tokens": {"type": "number"},
                "avg_output_tokens": {"type": "number"},
                "cache_hit_ratio": {"type": "number"},
                "input_cost_per_1m": {"type": "number"},
                "output_cost_per_1m": {"type": "number"},
                "cache_read_multiplier": {"type": "number"},
                "months": {"type": "integer"},
                "growth_mode": {"type": "string", "enum": ["flat", "linear", "compound"]},
                "monthly_growth_rate": {"type": "number"},
                "p95_volatility_pct": {"type": "number"},
                "monthly_budget_cap_usd": {"type": "number"},
            },
            "required": ["monthly_requests"],
        },
    },
    {
        "name": "model_tier_routing_cost",
        "description": "Calculate blended monthly cost and savings for a multi-tier model routing split.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_requests": {"type": "number"},
                "avg_input_tokens": {"type": "number"},
                "avg_output_tokens": {"type": "number"},
                "tiers": {"type": "array", "items": {"type": "object"}},
                "baseline_tier_id": {"type": "string"},
            },
            "required": ["monthly_requests", "tiers"],
        },
    },
    {
        "name": "compare_budget_scenarios",
        "description": "Compare named forecast scenarios side-by-side against a shared budget cap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenarios": {"type": "array", "items": {"type": "object"}},
                "months": {"type": "integer"},
                "monthly_budget_cap_usd": {"type": "number"},
            },
            "required": ["scenarios"],
        },
    },
    {
        "name": "estimate_unit_economics",
        "description": "Compute per-request cost, per-1k cost, and optional gross margin.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "avg_input_tokens": {"type": "number"},
                "avg_output_tokens": {"type": "number"},
                "cache_hit_ratio": {"type": "number"},
                "input_cost_per_1m": {"type": "number"},
                "output_cost_per_1m": {"type": "number"},
                "cache_read_multiplier": {"type": "number"},
                "revenue_per_request": {"type": "number"},
            },
        },
    },
]


def _unit_cost(
    avg_input_tokens: float,
    avg_output_tokens: float,
    cache_hit_ratio: float,
    input_cost_per_1m: float,
    output_cost_per_1m: float,
    cache_read_multiplier: float,
) -> float:
    if avg_input_tokens < 0 or avg_output_tokens < 0:
        raise ValueError("token averages must be >= 0")
    if not (0.0 <= cache_hit_ratio <= 1.0):
        raise ValueError("cache_hit_ratio must be in [0.0, 1.0]")
    if input_cost_per_1m < 0 or output_cost_per_1m < 0 or cache_read_multiplier < 0:
        raise ValueError("pricing values must be >= 0")

    cached_in = avg_input_tokens * cache_hit_ratio
    uncached_in = avg_input_tokens - cached_in
    eff_in = uncached_in + cached_in * cache_read_multiplier
    return (eff_in * input_cost_per_1m + avg_output_tokens * output_cost_per_1m) / 1_000_000.0


def forecast_monthly_spend(
    monthly_requests: float,
    avg_input_tokens: float = 1500.0,
    avg_output_tokens: float = 400.0,
    cache_hit_ratio: float = 0.0,
    input_cost_per_1m: float = 3.0,
    output_cost_per_1m: float = 15.0,
    cache_read_multiplier: float = 0.1,
    months: int = 12,
    growth_mode: str = "compound",
    monthly_growth_rate: float = 0.08,
    p95_volatility_pct: float = 20.0,
    monthly_budget_cap_usd: float | None = None,
) -> dict[str, Any]:
    """Project monthly P50 and P95 LLM spend across a forecast horizon."""
    base_req = float(monthly_requests)
    if base_req < 0:
        raise ValueError("monthly_requests must be >= 0")
    if months < 1 or months > 36:
        raise ValueError("months must be in [1, 36]")
    if growth_mode not in ("flat", "linear", "compound"):
        raise ValueError("growth_mode must be 'flat', 'linear', or 'compound'")
    if p95_volatility_pct < 0:
        raise ValueError("p95_volatility_pct must be >= 0")

    per_req = _unit_cost(
        avg_input_tokens, avg_output_tokens, cache_hit_ratio,
        input_cost_per_1m, output_cost_per_1m, cache_read_multiplier,
    )
    projections: list[dict[str, Any]] = []
    total_p50 = 0.0
    total_p95 = 0.0
    cap_breach_month: int | None = None

    for m in range(1, months + 1):
        if growth_mode == "flat":
            req_m = base_req
        elif growth_mode == "linear":
            req_m = base_req * (1.0 + monthly_growth_rate * (m - 1))
        else:
            req_m = base_req * ((1.0 + monthly_growth_rate) ** (m - 1))
        req_m = max(0.0, req_m)

        p50 = req_m * per_req
        # Volatility widens mildly with horizon sqrt(m).
        vol_mult = 1.0 + (p95_volatility_pct / 100.0) * math.sqrt(1.0 + (m - 1) * 0.12)
        p95 = p50 * vol_mult
        total_p50 += p50
        total_p95 += p95
        breached = monthly_budget_cap_usd is not None and p95 > float(monthly_budget_cap_usd)
        if breached and cap_breach_month is None:
            cap_breach_month = m

        projections.append({
            "month": m,
            "projected_requests": round(req_m),
            "p50_spend_usd": round(p50, 2),
            "p95_spend_usd": round(p95, 2),
            "exceeds_cap": breached,
        })

    return {
        "months": months,
        "growth_mode": growth_mode,
        "unit_cost_usd": round(per_req, 6),
        "total_p50_usd": round(total_p50, 2),
        "total_p95_usd": round(total_p95, 2),
        "monthly_budget_cap_usd": monthly_budget_cap_usd,
        "first_cap_breach_month": cap_breach_month,
        "projections": projections,
    }


def model_tier_routing_cost(
    monthly_requests: float,
    tiers: list[dict[str, Any]],
    avg_input_tokens: float = 1500.0,
    avg_output_tokens: float = 400.0,
    baseline_tier_id: str | None = None,
) -> dict[str, Any]:
    """Compute blended monthly cost and savings for a multi-tier routing mix."""
    if monthly_requests < 0:
        raise ValueError("monthly_requests must be >= 0")
    if not isinstance(tiers, list) or not tiers:
        raise ValueError("tiers must be a non-empty list")

    raw_shares = [max(0.0, float(t.get("share", 0.0))) for t in tiers]
    share_sum = sum(raw_shares)
    if share_sum <= 0:
        raise ValueError("tier shares must sum to > 0")

    breakdown: list[dict[str, Any]] = []
    blended_monthly = 0.0
    unit_costs: dict[str, float] = {}

    for t, rs in zip(tiers, raw_shares):
        tid = str(t.get("id", "tier"))
        share = rs / share_sum
        uc = _unit_cost(
            float(t.get("avg_input_tokens", avg_input_tokens)),
            float(t.get("avg_output_tokens", avg_output_tokens)),
            float(t.get("cache_hit_ratio", 0.0)),
            float(t.get("input_cost_per_1m", 3.0)),
            float(t.get("output_cost_per_1m", 15.0)),
            float(t.get("cache_read_multiplier", 0.1)),
        )
        unit_costs[tid] = uc
        reqs = monthly_requests * share
        spend = reqs * uc
        blended_monthly += spend
        breakdown.append({
            "tier_id": tid,
            "share_pct": round(share * 100.0, 2),
            "requests": round(reqs),
            "unit_cost_usd": round(uc, 6),
            "monthly_spend_usd": round(spend, 2),
        })

    if baseline_tier_id and baseline_tier_id in unit_costs:
        base_id = baseline_tier_id
    else:
        base_id = max(unit_costs.items(), key=lambda item: item[1])[0]
    baseline_monthly = monthly_requests * unit_costs[base_id]
    savings = max(0.0, baseline_monthly - blended_monthly)
    savings_pct = (savings / baseline_monthly * 100.0) if baseline_monthly > 0 else 0.0

    return {
        "monthly_requests": monthly_requests,
        "baseline_tier_id": base_id,
        "baseline_monthly_usd": round(baseline_monthly, 2),
        "blended_monthly_usd": round(blended_monthly, 2),
        "savings_monthly_usd": round(savings, 2),
        "savings_pct": round(savings_pct, 2),
        "tiers": breakdown,
    }


def compare_budget_scenarios(
    scenarios: list[dict[str, Any]],
    months: int = 12,
    monthly_budget_cap_usd: float | None = None,
) -> dict[str, Any]:
    """Compare named budget forecast scenarios side-by-side."""
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("scenarios must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for idx, sc in enumerate(scenarios):
        if not isinstance(sc, dict):
            raise ValueError(f"scenario[{idx}] must be an object")
        name = str(sc.get("name", f"scenario-{idx + 1}"))
        params = {k: v for k, v in sc.items() if k != "name"}
        params.setdefault("months", months)
        if monthly_budget_cap_usd is not None:
            params.setdefault("monthly_budget_cap_usd", monthly_budget_cap_usd)
        fc = forecast_monthly_spend(**params)
        rows.append({
            "name": name,
            "total_p50_usd": fc["total_p50_usd"],
            "total_p95_usd": fc["total_p95_usd"],
            "first_cap_breach_month": fc["first_cap_breach_month"],
            "unit_cost_usd": fc["unit_cost_usd"],
        })
    rows.sort(key=lambda r: r["total_p95_usd"])
    return {"scenario_count": len(rows), "lowest_cost_scenario": rows[0]["name"], "scenarios": rows}


def estimate_unit_economics(
    avg_input_tokens: float = 1500.0,
    avg_output_tokens: float = 400.0,
    cache_hit_ratio: float = 0.0,
    input_cost_per_1m: float = 3.0,
    output_cost_per_1m: float = 15.0,
    cache_read_multiplier: float = 0.1,
    revenue_per_request: float | None = None,
) -> dict[str, Any]:
    """Compute per-request cost, per-1k cost, and optional gross margin."""
    uc = _unit_cost(
        avg_input_tokens, avg_output_tokens, cache_hit_ratio,
        input_cost_per_1m, output_cost_per_1m, cache_read_multiplier,
    )
    out: dict[str, Any] = {
        "cost_per_request_usd": round(uc, 6),
        "cost_per_1k_requests_usd": round(uc * 1000.0, 4),
    }
    if revenue_per_request is not None:
        rev = float(revenue_per_request)
        margin = rev - uc
        margin_pct = (margin / rev * 100.0) if rev > 0 else 0.0
        out["revenue_per_request_usd"] = rev
        out["gross_profit_per_request_usd"] = round(margin, 6)
        out["gross_margin_pct"] = round(margin_pct, 2)
    return out


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "forecast_monthly_spend":
            result = forecast_monthly_spend(**args)
        elif tool_name == "model_tier_routing_cost":
            result = model_tier_routing_cost(**args)
        elif tool_name == "compare_budget_scenarios":
            result = compare_budget_scenarios(**args)
        elif tool_name == "estimate_unit_economics":
            result = estimate_unit_economics(**args)
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Scenario-based LLM spend forecaster")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
