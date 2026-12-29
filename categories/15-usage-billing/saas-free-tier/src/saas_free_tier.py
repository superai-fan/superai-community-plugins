"""Freemium Conversion & Free-Tier COGS Sim (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-saas-free-tier"


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_pct(value: Any, field: str, high: float = 100.0) -> float:
    num = _require_non_negative(value, field)
    if num > high:
        raise ValueError(f"{field} must be between 0 and {high}")
    return num


def model_freemium_economics(
    monthly_active_free_users: float,
    free_cogs_per_user_usd: float,
    conversion_rate_pct: float = 3.0,
    paid_arpu_usd: float = 39.0,
    paid_cogs_per_user_usd: float = 8.0,
    abuse_user_share_pct: float = 5.0,
    abuse_cogs_multiplier: float = 3.0,
) -> dict[str, Any]:
    """Model portfolio revenue, free-tier COGS, abuse overhead, and break-even conversion."""
    free_users = _require_non_negative(monthly_active_free_users, "monthly_active_free_users")
    free_cogs_u = _require_non_negative(free_cogs_per_user_usd, "free_cogs_per_user_usd")
    conv_pct = _require_pct(conversion_rate_pct, "conversion_rate_pct", 100.0)
    arpu = _require_non_negative(paid_arpu_usd, "paid_arpu_usd")
    paid_cogs_u = _require_non_negative(paid_cogs_per_user_usd, "paid_cogs_per_user_usd")
    abuse_share = _require_pct(abuse_user_share_pct, "abuse_user_share_pct", 100.0) / 100.0
    abuse_mult = _require_non_negative(abuse_cogs_multiplier, "abuse_cogs_multiplier")
    if abuse_mult < 1.0:
        raise ValueError("abuse_cogs_multiplier must be >= 1.0")

    conv = conv_pct / 100.0
    paid_users = free_users * conv
    normal_free = free_users * (1.0 - abuse_share)
    abuser_count = free_users * abuse_share

    normal_free_cogs = normal_free * free_cogs_u
    abuse_cogs = abuser_count * free_cogs_u * abuse_mult
    total_free_cogs = normal_free_cogs + abuse_cogs

    paid_revenue = paid_users * arpu
    paid_cogs = paid_users * paid_cogs_u
    paid_gross_profit = paid_revenue - paid_cogs
    unit_paid_gp = arpu - paid_cogs_u

    net_portfolio_gp = paid_gross_profit - total_free_cogs
    blended_margin_pct = round((net_portfolio_gp / paid_revenue) * 100.0, 2) if paid_revenue > 0.0 else 0.0
    implied_cac = round(total_free_cogs / paid_users, 2) if paid_users > 0.0 else None
    avg_free_cogs_eff = (1.0 - abuse_share) * free_cogs_u + abuse_share * free_cogs_u * abuse_mult
    breakeven_conv = round((avg_free_cogs_eff / unit_paid_gp) * 100.0, 2) if unit_paid_gp > 0.0 else None

    if net_portfolio_gp < 0.0:
        health = "burning_cash"
    elif blended_margin_pct < 40.0:
        health = "thin_margin"
    else:
        health = "sustainable"

    return {
        "plugin_id": PLUGIN_ID,
        "health": health,
        "free_users": round(free_users),
        "abuser_users": round(abuser_count),
        "paid_users": round(paid_users, 1),
        "paid_revenue_usd": round(paid_revenue, 2),
        "paid_cogs_usd": round(paid_cogs, 2),
        "normal_free_cogs_usd": round(normal_free_cogs, 2),
        "abuse_free_cogs_usd": round(abuse_cogs, 2),
        "total_free_cogs_usd": round(total_free_cogs, 2),
        "net_gross_profit_usd": round(net_portfolio_gp, 2),
        "blended_gross_margin_pct": blended_margin_pct,
        "implied_free_tier_cac_usd": implied_cac,
        "breakeven_conversion_pct": breakeven_conv,
        "free_cogs_per_paid_dollar": round(total_free_cogs / paid_revenue, 4) if paid_revenue > 0.0 else None,
    }


def sweep_conversion_rates(
    monthly_active_free_users: float,
    free_cogs_per_user_usd: float,
    conversion_rates_pct: list[float] | None = None,
    paid_arpu_usd: float = 39.0,
    paid_cogs_per_user_usd: float = 8.0,
    abuse_user_share_pct: float = 5.0,
    abuse_cogs_multiplier: float = 3.0,
) -> dict[str, Any]:
    """Sweep conversion rates showing cash burn vs sustainable margin regimes."""
    if conversion_rates_pct is None:
        rates = [0.5, 1.0, 2.0, 3.0, 5.0, 8.0]
    else:
        if not isinstance(rates := conversion_rates_pct, list) or not rates:
            raise ValueError("conversion_rates_pct must be a non-empty list")
        rates = [_require_pct(r, "conversion_rates_pct[]", 100.0) for r in rates]

    rows: list[dict[str, Any]] = []
    for rate in sorted(rates):
        res = model_freemium_economics(
            monthly_active_free_users=monthly_active_free_users,
            free_cogs_per_user_usd=free_cogs_per_user_usd,
            conversion_rate_pct=rate,
            paid_arpu_usd=paid_arpu_usd,
            paid_cogs_per_user_usd=paid_cogs_per_user_usd,
            abuse_user_share_pct=abuse_user_share_pct,
            abuse_cogs_multiplier=abuse_cogs_multiplier,
        )
        rows.append(
            {
                "conversion_rate_pct": rate,
                "paid_users": res["paid_users"],
                "paid_revenue_usd": res["paid_revenue_usd"],
                "net_gross_profit_usd": res["net_gross_profit_usd"],
                "blended_gross_margin_pct": res["blended_gross_margin_pct"],
                "health": res["health"],
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "scenario_count": len(rows),
        "scenarios": rows,
    }


def compare_free_quota_caps(
    monthly_active_free_users: float,
    candidate_caps: list[dict[str, Any]] | None = None,
    paid_arpu_usd: float = 39.0,
    paid_cogs_per_user_usd: float = 8.0,
    abuse_user_share_pct: float = 5.0,
    abuse_cogs_multiplier: float = 3.0,
) -> dict[str, Any]:
    """Compare candidate free-tier quota tiers balancing COGS and conversion lift."""
    if candidate_caps is None:
        caps = [
            {"cap_name": "tight", "free_cogs_per_user_usd": 0.15, "conversion_rate_pct": 2.8},
            {"cap_name": "balanced", "free_cogs_per_user_usd": 0.35, "conversion_rate_pct": 4.2},
            {"cap_name": "generous", "free_cogs_per_user_usd": 0.85, "conversion_rate_pct": 4.8},
        ]
    else:
        if not isinstance(caps := candidate_caps, list) or not caps:
            raise ValueError("candidate_caps must be a non-empty list")

    rows: list[dict[str, Any]] = []
    for idx, cap in enumerate(caps):
        if not isinstance(cap, dict):
            raise ValueError(f"candidate_caps[{idx}] must be an object")
        name = str(cap.get("cap_name", f"cap-{idx}")).strip() or f"cap-{idx}"
        res = model_freemium_economics(
            monthly_active_free_users=monthly_active_free_users,
            free_cogs_per_user_usd=cap.get("free_cogs_per_user_usd", 0.35),
            conversion_rate_pct=cap.get("conversion_rate_pct", 3.0),
            paid_arpu_usd=paid_arpu_usd,
            paid_cogs_per_user_usd=paid_cogs_per_user_usd,
            abuse_user_share_pct=abuse_user_share_pct,
            abuse_cogs_multiplier=abuse_cogs_multiplier,
        )
        rows.append(
            {
                "cap_name": name,
                "total_free_cogs_usd": res["total_free_cogs_usd"],
                "paid_revenue_usd": res["paid_revenue_usd"],
                "net_gross_profit_usd": res["net_gross_profit_usd"],
                "blended_gross_margin_pct": res["blended_gross_margin_pct"],
                "health": res["health"],
            }
        )
    best = max(rows, key=lambda r: (r["net_gross_profit_usd"], r["blended_gross_margin_pct"]))
    return {
        "plugin_id": PLUGIN_ID,
        "recommended_cap": best["cap_name"],
        "caps": rows,
    }


def simulate_abuse_mitigation(
    monthly_active_free_users: float,
    free_cogs_per_user_usd: float,
    abuse_user_share_pct: float = 8.0,
    abuse_cogs_multiplier: float = 4.0,
    block_rate_pct: float = 80.0,
) -> dict[str, Any]:
    """Quantify monthly and annual COGS saved by blocking free-tier abuse accounts."""
    block_frac = _require_pct(block_rate_pct, "block_rate_pct", 100.0) / 100.0
    before = model_freemium_economics(
        monthly_active_free_users=monthly_active_free_users,
        free_cogs_per_user_usd=free_cogs_per_user_usd,
        abuse_user_share_pct=abuse_user_share_pct,
        abuse_cogs_multiplier=abuse_cogs_multiplier,
    )
    saved_m = before["abuse_free_cogs_usd"] * block_frac
    after_free_cogs = before["total_free_cogs_usd"] - saved_m
    return {
        "plugin_id": PLUGIN_ID,
        "block_rate_pct": round(block_frac * 100.0, 2),
        "free_cogs_before_usd": before["total_free_cogs_usd"],
        "free_cogs_after_usd": round(after_free_cogs, 2),
        "monthly_savings_usd": round(saved_m, 2),
        "annual_savings_usd": round(saved_m * 12.0, 2),
        "free_cogs_reduction_pct": round((saved_m / before["total_free_cogs_usd"]) * 100.0, 2)
        if before["total_free_cogs_usd"] > 0.0
        else 0.0,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "model_freemium_economics",
        "description": "Model free-tier COGS, abuse overhead, paid margin, and break-even conversion.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_active_free_users", "free_cogs_per_user_usd"],
            "properties": {
                "monthly_active_free_users": {"type": "number", "minimum": 0},
                "free_cogs_per_user_usd": {"type": "number", "minimum": 0},
                "conversion_rate_pct": {"type": "number", "default": 3.0},
                "paid_arpu_usd": {"type": "number", "default": 39.0},
                "paid_cogs_per_user_usd": {"type": "number", "default": 8.0},
                "abuse_user_share_pct": {"type": "number", "default": 5.0},
                "abuse_cogs_multiplier": {"type": "number", "default": 3.0},
            },
        },
    },
    {
        "name": "sweep_conversion_rates",
        "description": "Sweep paid conversion rates across profitable and cash-burning regimes.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_active_free_users", "free_cogs_per_user_usd"],
            "properties": {
                "monthly_active_free_users": {"type": "number", "minimum": 0},
                "free_cogs_per_user_usd": {"type": "number", "minimum": 0},
                "conversion_rates_pct": {"type": "array", "items": {"type": "number"}},
            },
        },
    },
    {
        "name": "compare_free_quota_caps",
        "description": "Compare candidate free-tier quota tiers balancing COGS and conversion lift.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_active_free_users"],
            "properties": {
                "monthly_active_free_users": {"type": "number", "minimum": 0},
                "candidate_caps": {"type": "array"},
            },
        },
    },
    {
        "name": "simulate_abuse_mitigation",
        "description": "Estimate monthly and annual COGS saved from blocking free-tier abuse.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_active_free_users", "free_cogs_per_user_usd"],
            "properties": {
                "monthly_active_free_users": {"type": "number", "minimum": 0},
                "free_cogs_per_user_usd": {"type": "number", "minimum": 0},
                "block_rate_pct": {"type": "number", "default": 80.0},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the freemium COGS simulator."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "model_freemium_economics":
        return model_freemium_economics(**args)
    if name == "sweep_conversion_rates":
        return sweep_conversion_rates(**args)
    if name == "compare_free_quota_caps":
        return compare_free_quota_caps(**args)
    if name == "simulate_abuse_mitigation":
        return simulate_abuse_mitigation(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Freemium Conversion & Free-Tier COGS Sim")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
