"""Monthly Cloud Forecast vs Actual Variance (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-finops-budget-var"


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return value


def _parse_budget_items(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("items must be a non-empty list")
    parsed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"items[{idx}] must be an object")
        team = str(entry.get("team", "")).strip()
        if not team:
            raise ValueError(f"items[{idx}].team is required")
        if team in seen:
            raise ValueError(f"Duplicate team: {team}")
        seen.add(team)
        budget = _require_non_negative(entry.get("budget_usd", 0.0), f"items[{idx}].budget_usd")
        actual = _require_non_negative(entry.get("actual_usd", 0.0), f"items[{idx}].actual_usd")
        forecast = (
            _require_non_negative(entry["forecast_usd"], f"items[{idx}].forecast_usd")
            if entry.get("forecast_usd") is not None
            else budget
        )
        driver = str(entry.get("driver", "unspecified")).strip() or "unspecified"
        parsed.append(
            {
                "team": team,
                "budget_usd": budget,
                "forecast_usd": forecast,
                "actual_usd": actual,
                "driver": driver,
            }
        )
    return parsed


def evaluate_budget_variance(
    items: list[dict[str, Any]],
    watch_threshold_pct: float = 5.0,
    unfavorable_threshold_pct: float = 10.0,
) -> dict[str, Any]:
    """Compare budget, forecast, and actual spend across teams."""
    records = _parse_budget_items(items)
    watch_p = _require_non_negative(watch_threshold_pct, "watch_threshold_pct")
    unfav_p = _require_non_negative(unfavorable_threshold_pct, "unfavorable_threshold_pct")
    if watch_p > unfav_p:
        raise ValueError("watch_threshold_pct must be <= unfavorable_threshold_pct")

    rows: list[dict[str, Any]] = []
    tot_budget = 0.0
    tot_forecast = 0.0
    tot_actual = 0.0
    status_counts = {"favorable": 0, "on_track": 0, "watch": 0, "unfavorable": 0}

    for rec in records:
        b, f, a = rec["budget_usd"], rec["forecast_usd"], rec["actual_usd"]
        tot_budget += b
        tot_forecast += f
        tot_actual += a
        var_usd = a - b
        var_pct = round((var_usd / b) * 100.0, 2) if b > 0.0 else (100.0 if a > 0.0 else 0.0)
        fcst_var_usd = a - f
        fcst_var_pct = round((fcst_var_usd / f) * 100.0, 2) if f > 0.0 else (100.0 if a > 0.0 else 0.0)
        util_pct = round((a / b) * 100.0, 2) if b > 0.0 else 0.0

        if var_pct >= unfav_p:
            status = "unfavorable"
        elif var_pct >= watch_p:
            status = "watch"
        elif var_pct <= -watch_p:
            status = "favorable"
        else:
            status = "on_track"
        status_counts[status] += 1

        rows.append(
            {
                "team": rec["team"],
                "driver": rec["driver"],
                "budget_usd": round(b, 2),
                "forecast_usd": round(f, 2),
                "actual_usd": round(a, 2),
                "variance_vs_budget_usd": round(var_usd, 2),
                "variance_vs_budget_pct": var_pct,
                "variance_vs_forecast_usd": round(fcst_var_usd, 2),
                "variance_vs_forecast_pct": fcst_var_pct,
                "utilization_pct": util_pct,
                "status": status,
            }
        )

    rows.sort(key=lambda r: (-r["variance_vs_budget_usd"], r["team"]))
    net_var = tot_actual - tot_budget
    net_var_pct = round((net_var / tot_budget) * 100.0, 2) if tot_budget > 0.0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "team_count": len(records),
            "total_budget_usd": round(tot_budget, 2),
            "total_forecast_usd": round(tot_forecast, 2),
            "total_actual_usd": round(tot_actual, 2),
            "net_variance_usd": round(net_var, 2),
            "net_variance_pct": net_var_pct,
            "portfolio_utilization_pct": round((tot_actual / tot_budget) * 100.0, 2) if tot_budget > 0.0 else 0.0,
            "status_counts": status_counts,
        },
        "teams": rows,
    }


def project_month_end_run_rate(
    items: list[dict[str, Any]],
    elapsed_days: int,
    days_in_month: int = 30,
) -> dict[str, Any]:
    """Extrapolate MTD spend to month-end and compute remaining daily cap."""
    elapsed = _require_positive_int(elapsed_days, "elapsed_days")
    total_days = _require_positive_int(days_in_month, "days_in_month")
    if elapsed > total_days:
        raise ValueError("elapsed_days must be <= days_in_month")
    records = _parse_budget_items(items)
    remaining_days = total_days - elapsed

    projections: list[dict[str, Any]] = []
    tot_budget = 0.0
    tot_projected = 0.0
    for rec in records:
        mtd = rec["actual_usd"]
        daily_pace = mtd / elapsed
        projected = daily_pace * total_days
        overrun = projected - rec["budget_usd"]
        rem_budget = max(0.0, rec["budget_usd"] - mtd)
        safe_daily_cap = (rem_budget / remaining_days) if remaining_days > 0 else 0.0
        tot_budget += rec["budget_usd"]
        tot_projected += projected
        projections.append(
            {
                "team": rec["team"],
                "mtd_actual_usd": round(mtd, 2),
                "budget_usd": round(rec["budget_usd"], 2),
                "daily_pace_usd": round(daily_pace, 2),
                "projected_month_end_usd": round(projected, 2),
                "projected_variance_usd": round(overrun, 2),
                "safe_remaining_daily_cap_usd": round(safe_daily_cap, 2),
                "on_pace_to_exceed": overrun > 0.0,
            }
        )
    projections.sort(key=lambda r: (-r["projected_variance_usd"], r["team"]))
    return {
        "plugin_id": PLUGIN_ID,
        "elapsed_days": elapsed,
        "days_in_month": total_days,
        "remaining_days": remaining_days,
        "total_budget_usd": round(tot_budget, 2),
        "total_projected_month_end_usd": round(tot_projected, 2),
        "total_projected_variance_usd": round(tot_projected - tot_budget, 2),
        "teams": projections,
    }


def track_forecast_accuracy(periods: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute WAPE, MAPE, and bias error across historical forecast-vs-actual periods."""
    if not isinstance(periods, list) or not periods:
        raise ValueError("periods must be a non-empty list")
    abs_err_sum = 0.0
    signed_err_sum = 0.0
    actual_sum = 0.0
    ape_list: list[float] = []
    under_forecasts = 0
    for idx, entry in enumerate(periods):
        if not isinstance(entry, dict):
            raise ValueError(f"periods[{idx}] must be an object")
        fcst = _require_non_negative(entry.get("forecast_usd", 0.0), f"periods[{idx}].forecast_usd")
        act = _require_non_negative(entry.get("actual_usd", 0.0), f"periods[{idx}].actual_usd")
        err = act - fcst
        abs_err_sum += abs(err)
        signed_err_sum += err
        actual_sum += act
        if act > 0.0:
            ape_list.append(abs(err) / act * 100.0)
        if err > 0.0:
            under_forecasts += 1

    wape = round((abs_err_sum / actual_sum) * 100.0, 2) if actual_sum > 0.0 else 0.0
    mape = round(sum(ape_list) / len(ape_list), 2) if ape_list else 0.0
    bias_pct = round((signed_err_sum / actual_sum) * 100.0, 2) if actual_sum > 0.0 else 0.0
    if bias_pct > 5.0:
        bias_label = "systematic_under_forecast"
    elif bias_pct < -5.0:
        bias_label = "systematic_over_forecast"
    else:
        bias_label = "balanced"
    return {
        "plugin_id": PLUGIN_ID,
        "period_count": len(periods),
        "wape_pct": wape,
        "mape_pct": mape,
        "bias_pct": bias_pct,
        "bias_classification": bias_label,
        "under_forecast_count": under_forecasts,
    }


def generate_variance_actions(
    items: list[dict[str, Any]],
    watch_threshold_pct: float = 5.0,
    unfavorable_threshold_pct: float = 10.0,
) -> dict[str, Any]:
    """Generate prioritized governance and remediation triggers for over-budget teams."""
    evaluated = evaluate_budget_variance(items, watch_threshold_pct, unfavorable_threshold_pct)
    actions: list[dict[str, Any]] = []
    for team in evaluated["teams"]:
        status = team["status"]
        var_usd = team["variance_vs_budget_usd"]
        var_pct = team["variance_vs_budget_pct"]
        if status == "unfavorable" and var_pct >= 25.0:
            action = "escalate_exec_approval_and_throttle_non_prod"
            priority = "p0"
        elif status == "unfavorable":
            action = "review_scaling_policy_and_reallocate_budget"
            priority = "p1"
        elif status == "watch":
            action = "enable_daily_burn_digest_and_owner_check"
            priority = "p2"
        elif status == "favorable" and abs(var_pct) >= 15.0:
            action = "candidate_donor_for_budget_reallocation"
            priority = "info"
        else:
            continue
        actions.append(
            {
                "team": team["team"],
                "priority": priority,
                "status": status,
                "variance_vs_budget_usd": var_usd,
                "variance_vs_budget_pct": var_pct,
                "driver": team["driver"],
                "recommended_action": action,
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "action_count": len(actions),
        "actions": actions,
    }


_ITEMS_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "required": ["team", "budget_usd", "actual_usd"],
        "properties": {
            "team": {"type": "string"},
            "budget_usd": {"type": "number", "minimum": 0},
            "forecast_usd": {"type": "number", "minimum": 0},
            "actual_usd": {"type": "number", "minimum": 0},
            "driver": {"type": "string"},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_budget_variance",
        "description": "Compute budget-vs-forecast-vs-actual variance and status per team.",
        "inputSchema": {
            "type": "object",
            "required": ["items"],
            "properties": {
                "items": _ITEMS_SCHEMA,
                "watch_threshold_pct": {"type": "number", "default": 5.0},
                "unfavorable_threshold_pct": {"type": "number", "default": 10.0},
            },
        },
    },
    {
        "name": "project_month_end_run_rate",
        "description": "Extrapolate MTD spend to month-end and calculate safe remaining daily caps.",
        "inputSchema": {
            "type": "object",
            "required": ["items", "elapsed_days"],
            "properties": {
                "items": _ITEMS_SCHEMA,
                "elapsed_days": {"type": "integer", "minimum": 1},
                "days_in_month": {"type": "integer", "default": 30},
            },
        },
    },
    {
        "name": "track_forecast_accuracy",
        "description": "Compute WAPE, MAPE, and bias across historical forecast-vs-actual periods.",
        "inputSchema": {
            "type": "object",
            "required": ["periods"],
            "properties": {
                "periods": {"type": "array", "minItems": 1},
            },
        },
    },
    {
        "name": "generate_variance_actions",
        "description": "Generate prioritized corrective action triggers for over-budget teams.",
        "inputSchema": {
            "type": "object",
            "required": ["items"],
            "properties": {
                "items": _ITEMS_SCHEMA,
                "watch_threshold_pct": {"type": "number", "default": 5.0},
                "unfavorable_threshold_pct": {"type": "number", "default": 10.0},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the budget variance analyzer."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "evaluate_budget_variance":
        return evaluate_budget_variance(**args)
    if name == "project_month_end_run_rate":
        return project_month_end_run_rate(**args)
    if name == "track_forecast_accuracy":
        return track_forecast_accuracy(**args)
    if name == "generate_variance_actions":
        return generate_variance_actions(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Monthly Cloud Forecast vs Actual Variance")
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
