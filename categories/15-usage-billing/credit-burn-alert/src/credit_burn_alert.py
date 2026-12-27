"""Prepaid Grant & Commitment Burn Projector (superai-credit-burn-alert).

Pure Python 3.12 stdlib MCP plugin projecting prepaid credit and commitment
runway under linear, exponential, and seasonal burn models, flagging early
exhaustion or expiring unused grants.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-credit-burn-alert"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "project_credit_runway",
        "description": (
            "Project remaining prepaid credit balance day-by-day under linear, "
            "exponential, or seasonal burn curves until exhaustion or expiry."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "remaining_usd": {"type": "number", "minimum": 0},
                "daily_burn_usd": {"type": "number", "minimum": 0},
                "days_until_expiry": {"type": "integer", "minimum": 1},
                "model": {"type": "string", "enum": ["linear", "exponential", "seasonal"], "default": "linear"},
                "monthly_growth_rate": {"type": "number", "minimum": -0.5, "maximum": 2.0, "default": 0.1},
                "weekend_factor": {"type": "number", "minimum": 0.0, "maximum": 2.0, "default": 0.6},
                "as_of_date": {"type": "string"},
            },
            "required": ["remaining_usd", "daily_burn_usd", "days_until_expiry"],
        },
    },
    {
        "name": "audit_grant_portfolio",
        "description": (
            "Audit a portfolio of prepaid grants and commitments for early "
            "exhaustion, expiring unused waste, and pacing status."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "grants": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "waste_warn_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 15.0},
            },
            "required": ["grants"],
        },
    },
    {
        "name": "calculate_optimal_burn_pace",
        "description": (
            "Compute the target daily burn rate required to consume a grant "
            "evenly before expiry and compare against current pace."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "remaining_usd": {"type": "number", "minimum": 0},
                "days_until_expiry": {"type": "integer", "minimum": 1},
                "current_daily_burn_usd": {"type": "number", "minimum": 0, "default": 0.0},
            },
            "required": ["remaining_usd", "days_until_expiry"],
        },
    },
    {
        "name": "generate_burn_alerts",
        "description": (
            "Generate prioritized alerts and recommended actions across a prepaid "
            "credit grant portfolio."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "grants": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "early_exhaust_warn_days": {"type": "integer", "minimum": 1, "default": 14},
                "waste_warn_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 15.0},
            },
            "required": ["grants"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def _parse_date(raw: str | None) -> dt.date:
    if not raw:
        return dt.date(2026, 12, 1)
    try:
        return dt.date.fromisoformat(str(raw).strip()[:10])
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date: {raw!r}") from exc


def project_credit_runway(
    remaining_usd: float,
    daily_burn_usd: float,
    days_until_expiry: int,
    model: str = "linear",
    monthly_growth_rate: float = 0.1,
    weekend_factor: float = 0.6,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Simulate remaining credit balance until exhaustion or expiry."""
    rem = _num(remaining_usd, "remaining_usd", minimum=0.0)
    burn0 = _num(daily_burn_usd, "daily_burn_usd", minimum=0.0)
    days = int(_num(days_until_expiry, "days_until_expiry", minimum=1))
    if model not in {"linear", "exponential", "seasonal"}:
        raise ValueError(f"Unsupported projection model: {model!r}.")
    growth_m = _num(monthly_growth_rate, "monthly_growth_rate", minimum=-0.5, maximum=2.0)
    wk_factor = _num(weekend_factor, "weekend_factor", minimum=0.0, maximum=2.0)
    start_date = _parse_date(as_of_date)

    daily_growth = (1.0 + growth_m) ** (1.0 / 30.0) if model == "exponential" else 1.0
    balance = rem
    exhaust_day: int | None = 0 if rem == 0 else None
    projected_spent = 0.0

    for day in range(1, days + 1):
        cur_date = start_date + dt.timedelta(days=day)
        if model == "exponential":
            spend_today = burn0 * (daily_growth ** (day - 1))
        elif model == "seasonal":
            spend_today = burn0 * (wk_factor if cur_date.weekday() >= 5 else 1.0)
        else:
            spend_today = burn0

        used = min(balance, spend_today)
        balance -= used
        projected_spent += used
        if exhaust_day is None and balance <= 1e-6:
            exhaust_day = day

    expiry_date = start_date + dt.timedelta(days=days)
    exhaust_date = (start_date + dt.timedelta(days=exhaust_day)).isoformat() if exhaust_day is not None else None
    waste_pct = (balance / rem * 100.0) if rem > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "model": model,
        "starting_remaining_usd": round(rem, 2),
        "days_until_expiry": days,
        "expiry_date": expiry_date.isoformat(),
        "projected_spent_usd": round(projected_spent, 2),
        "projected_unused_at_expiry_usd": round(balance, 2),
        "unused_waste_pct": round(waste_pct, 2),
        "exhausts_before_expiry": exhaust_day is not None and exhaust_day < days,
        "runway_days": exhaust_day,
        "projected_exhaustion_date": exhaust_date,
    }


def calculate_optimal_burn_pace(
    remaining_usd: float,
    days_until_expiry: int,
    current_daily_burn_usd: float = 0.0,
) -> dict[str, Any]:
    """Compute target daily burn rate to exhaust grant evenly before expiry."""
    rem = _num(remaining_usd, "remaining_usd", minimum=0.0)
    days = int(_num(days_until_expiry, "days_until_expiry", minimum=1))
    current = _num(current_daily_burn_usd, "current_daily_burn_usd", minimum=0.0)
    target_daily = rem / days
    pace_ratio = (current / target_daily) if target_daily > 0 else (0.0 if current == 0 else 999.0)
    delta_daily = current - target_daily

    return {
        "plugin_id": PLUGIN_ID,
        "remaining_usd": round(rem, 2),
        "days_until_expiry": days,
        "target_daily_burn_usd": round(target_daily, 2),
        "current_daily_burn_usd": round(current, 2),
        "daily_pace_delta_usd": round(delta_daily, 2),
        "pace_ratio": round(pace_ratio, 3),
    }


def audit_grant_portfolio(
    grants: list[dict[str, Any]],
    as_of_date: str | None = None,
    waste_warn_pct: float = 15.0,
) -> dict[str, Any]:
    """Classify each grant in a portfolio by exhaustion vs expiring-waste risk."""
    if not isinstance(grants, list) or not grants:
        raise ValueError("'grants' must be a non-empty list.")
    warn_pct = _num(waste_warn_pct, "waste_warn_pct", minimum=0.0, maximum=100.0)

    counts = {"exhausted": 0, "early_exhaustion": 0, "expiring_waste": 0, "on_track": 0}
    total_waste = 0.0
    total_remaining = 0.0
    results: list[dict[str, Any]] = []

    for idx, g in enumerate(grants):
        if not isinstance(g, dict):
            raise ValueError(f"grants[{idx}] must be an object.")
        gid = str(g.get("id", f"grant_{idx + 1}"))
        rem = _num(g.get("remaining_usd", 0.0), f"{gid}.remaining_usd", minimum=0.0)
        burn = _num(g.get("daily_burn_usd", 0.0), f"{gid}.daily_burn_usd", minimum=0.0)
        days = int(_num(g.get("days_until_expiry", 30), f"{gid}.days_until_expiry", minimum=1))
        model = str(g.get("model", "linear"))

        proj = project_credit_runway(rem, burn, days, model=model, as_of_date=as_of_date)
        total_remaining += rem
        if rem <= 0:
            status = "exhausted"
        elif proj["exhausts_before_expiry"]:
            status = "early_exhaustion"
        elif proj["unused_waste_pct"] >= warn_pct:
            status = "expiring_waste"
            total_waste += proj["projected_unused_at_expiry_usd"]
        else:
            status = "on_track"
        counts[status] += 1
        results.append(
            {
                "id": gid,
                "status": status,
                "remaining_usd": round(rem, 2),
                "runway_days": proj["runway_days"],
                "days_until_expiry": days,
                "projected_unused_usd": proj["projected_unused_at_expiry_usd"],
                "unused_waste_pct": proj["unused_waste_pct"],
                "projected_exhaustion_date": proj["projected_exhaustion_date"],
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "grants_audited": len(grants),
        "total_remaining_usd": round(total_remaining, 2),
        "total_at_risk_waste_usd": round(total_waste, 2),
        "status_counts": counts,
        "grants": results,
    }


def generate_burn_alerts(
    grants: list[dict[str, Any]],
    as_of_date: str | None = None,
    early_exhaust_warn_days: int = 14,
    waste_warn_pct: float = 15.0,
) -> dict[str, Any]:
    """Emit prioritized action alerts for a credit grant portfolio."""
    audit = audit_grant_portfolio(grants, as_of_date=as_of_date, waste_warn_pct=waste_warn_pct)
    alerts: list[dict[str, Any]] = []

    for g in audit["grants"]:
        if g["status"] == "exhausted":
            alerts.append({"grant_id": g["id"], "severity": "critical", "code": "exhausted", "message": "Grant balance is depleted; traffic may shift to on-demand rates."})
        elif g["status"] == "early_exhaustion":
            sev = "high" if (g["runway_days"] is not None and g["runway_days"] <= early_exhaust_warn_days) else "medium"
            alerts.append(
                {
                    "grant_id": g["id"],
                    "severity": sev,
                    "code": "early_exhaustion",
                    "message": f"Runs out in {g['runway_days']}d (on {g['projected_exhaustion_date']}), ahead of {g['days_until_expiry']}d expiry.",
                }
            )
        elif g["status"] == "expiring_waste":
            sev = "high" if g["projected_unused_usd"] >= 1000.0 else "medium"
            alerts.append(
                {
                    "grant_id": g["id"],
                    "severity": sev,
                    "code": "expiring_waste",
                    "message": f"${g['projected_unused_usd']:.2f} ({g['unused_waste_pct']:.1f}%) projected to expire unused; shift eligible batch jobs.",
                }
            )

    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    alerts.sort(key=lambda a: order.get(a["severity"], 9))
    return {
        "plugin_id": PLUGIN_ID,
        "alert_count": len(alerts),
        "alerts": alerts,
        "portfolio_summary": audit["status_counts"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "project_credit_runway":
        return project_credit_runway(
            remaining_usd=args.get("remaining_usd", 0),
            daily_burn_usd=args.get("daily_burn_usd", 0),
            days_until_expiry=int(args.get("days_until_expiry", 30)),
            model=str(args.get("model", "linear")),
            monthly_growth_rate=float(args.get("monthly_growth_rate", 0.1)),
            weekend_factor=float(args.get("weekend_factor", 0.6)),
            as_of_date=args.get("as_of_date"),
        )
    if name == "audit_grant_portfolio":
        return audit_grant_portfolio(
            grants=args.get("grants", []),
            as_of_date=args.get("as_of_date"),
            waste_warn_pct=float(args.get("waste_warn_pct", 15.0)),
        )
    if name == "calculate_optimal_burn_pace":
        return calculate_optimal_burn_pace(
            remaining_usd=args.get("remaining_usd", 0),
            days_until_expiry=int(args.get("days_until_expiry", 30)),
            current_daily_burn_usd=float(args.get("current_daily_burn_usd", 0.0)),
        )
    if name == "generate_burn_alerts":
        return generate_burn_alerts(
            grants=args.get("grants", []),
            as_of_date=args.get("as_of_date"),
            early_exhaust_warn_days=int(args.get("early_exhaust_warn_days", 14)),
            waste_warn_pct=float(args.get("waste_warn_pct", 15.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Prepaid Grant & Commitment Burn Projector CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
