"""Idle Environment & Off-Hours Savings Lab (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from typing import Any

PLUGIN_ID = "superai-finops-idle-audit"

HOURS_PER_WEEK = 168.0
HOURS_PER_YEAR = 8760.0
MONTHS_PER_YEAR = 12.0
VALID_TIERS = ("dev", "qa", "staging", "sandbox", "prod")

DEFAULT_SCHEDULES: dict[str, dict[str, float]] = {
    "strict_9to6": {"active_hours_per_weekday": 9.0, "active_weekdays": 5.0, "holidays_per_year": 11.0},
    "extended_8to8": {"active_hours_per_weekday": 12.0, "active_weekdays": 5.0, "holidays_per_year": 11.0},
    "weekday_24h": {"active_hours_per_weekday": 24.0, "active_weekdays": 5.0, "holidays_per_year": 11.0},
}


@dataclass(frozen=True)
class EnvironmentSpec:
    """Validated cloud environment cost and sleep-eligibility metadata."""

    env_id: str
    tier: str
    owner: str
    monthly_compute_usd: float
    monthly_storage_usd: float
    always_on_floor_pct: float
    current_active_hours_per_week: float
    sleep_eligible: bool


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_range(value: Any, field: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < low or num > high:
        raise ValueError(f"{field} must be between {low} and {high}")
    return num


def _parse_environments(raw: Any) -> list[EnvironmentSpec]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("environments must be a non-empty list")
    parsed: list[EnvironmentSpec] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"environments[{idx}] must be an object")
        env_id = str(entry.get("env_id", "")).strip()
        if not env_id:
            raise ValueError(f"environments[{idx}].env_id is required")
        if env_id in seen:
            raise ValueError(f"Duplicate env_id: {env_id}")
        seen.add(env_id)
        tier = str(entry.get("tier", "dev")).strip().lower()
        if tier not in VALID_TIERS:
            raise ValueError(f"environments[{idx}].tier must be one of {VALID_TIERS}")
        owner = str(entry.get("owner", "platform")).strip() or "platform"
        compute_usd = _require_non_negative(entry.get("monthly_compute_usd", 0.0), f"environments[{idx}].monthly_compute_usd")
        storage_usd = _require_non_negative(entry.get("monthly_storage_usd", 0.0), f"environments[{idx}].monthly_storage_usd")
        floor_pct = _require_range(entry.get("always_on_floor_pct", 5.0), f"environments[{idx}].always_on_floor_pct", 0.0, 100.0)
        cur_hours = _require_range(
            entry.get("current_active_hours_per_week", HOURS_PER_WEEK),
            f"environments[{idx}].current_active_hours_per_week",
            0.0,
            HOURS_PER_WEEK,
        )
        default_eligible = tier != "prod"
        sleep_eligible = bool(entry.get("sleep_eligible", default_eligible))
        if tier == "prod":
            sleep_eligible = False
        parsed.append(
            EnvironmentSpec(
                env_id=env_id,
                tier=tier,
                owner=owner,
                monthly_compute_usd=compute_usd,
                monthly_storage_usd=storage_usd,
                always_on_floor_pct=floor_pct,
                current_active_hours_per_week=cur_hours,
                sleep_eligible=sleep_eligible,
            )
        )
    return parsed


def _annual_active_hours(active_hours_per_weekday: float, active_weekdays: float, holidays_per_year: float) -> float:
    base_weekly = active_hours_per_weekday * active_weekdays
    holiday_hours_saved = holidays_per_year * active_hours_per_weekday
    return max(0.0, min(HOURS_PER_YEAR, base_weekly * 52.0 - holiday_hours_saved))


def audit_idle_savings(
    environments: list[dict[str, Any]],
    active_hours_per_weekday: float = 10.0,
    active_weekdays: float = 5.0,
    holidays_per_year: float = 11.0,
    ad_hoc_wakeup_pct: float = 5.0,
) -> dict[str, Any]:
    """Quantify monthly and annual savings from sleeping non-prod environments off-hours."""
    records = _parse_environments(environments)
    hrs_day = _require_range(active_hours_per_weekday, "active_hours_per_weekday", 0.0, 24.0)
    days_wk = _require_range(active_weekdays, "active_weekdays", 0.0, 7.0)
    holidays = _require_range(holidays_per_year, "holidays_per_year", 0.0, 60.0)
    wakeup_pct = _require_range(ad_hoc_wakeup_pct, "ad_hoc_wakeup_pct", 0.0, 100.0)

    target_annual_hrs = _annual_active_hours(hrs_day, days_wk, holidays)
    rows: list[dict[str, Any]] = []
    tot_baseline_m = 0.0
    tot_scheduled_m = 0.0
    tot_savings_m = 0.0
    eligible_count = 0

    for env in records:
        base_m = env.monthly_compute_usd + env.monthly_storage_usd
        tot_baseline_m += base_m
        cur_annual_hrs = env.current_active_hours_per_week * 52.0
        if not env.sleep_eligible or cur_annual_hrs <= target_annual_hrs or env.monthly_compute_usd == 0.0:
            sched_m = base_m
            sav_m = 0.0
            sleep_share_pct = 0.0
            reason = "protected_prod" if env.tier == "prod" else ("already_optimized" if env.sleep_eligible else "excluded")
        else:
            eligible_count += 1
            raw_sleep_frac = (cur_annual_hrs - target_annual_hrs) / cur_annual_hrs
            effective_sleep_frac = raw_sleep_frac * (1.0 - wakeup_pct / 100.0)
            sleepable_compute = env.monthly_compute_usd * (1.0 - env.always_on_floor_pct / 100.0)
            sav_m = sleepable_compute * effective_sleep_frac
            sched_m = base_m - sav_m
            sleep_share_pct = round(effective_sleep_frac * 100.0, 2)
            reason = "eligible"
        tot_scheduled_m += sched_m
        tot_savings_m += sav_m
        rows.append(
            {
                "env_id": env.env_id,
                "tier": env.tier,
                "owner": env.owner,
                "status": reason,
                "baseline_monthly_usd": round(base_m, 2),
                "scheduled_monthly_usd": round(sched_m, 2),
                "monthly_savings_usd": round(sav_m, 2),
                "annual_savings_usd": round(sav_m * MONTHS_PER_YEAR, 2),
                "savings_pct": round((sav_m / base_m) * 100.0, 2) if base_m > 0.0 else 0.0,
                "effective_sleep_pct": sleep_share_pct,
            }
        )

    rows.sort(key=lambda r: (-r["monthly_savings_usd"], r["env_id"]))
    return {
        "plugin_id": PLUGIN_ID,
        "schedule": {
            "active_hours_per_weekday": hrs_day,
            "active_weekdays": days_wk,
            "holidays_per_year": holidays,
            "target_annual_active_hours": round(target_annual_hrs, 1),
            "ad_hoc_wakeup_pct": wakeup_pct,
        },
        "summary": {
            "environment_count": len(records),
            "eligible_count": eligible_count,
            "baseline_monthly_usd": round(tot_baseline_m, 2),
            "scheduled_monthly_usd": round(tot_scheduled_m, 2),
            "monthly_savings_usd": round(tot_savings_m, 2),
            "annual_savings_usd": round(tot_savings_m * MONTHS_PER_YEAR, 2),
            "blended_savings_pct": round((tot_savings_m / tot_baseline_m) * 100.0, 2) if tot_baseline_m > 0.0 else 0.0,
        },
        "environments": rows,
    }


def compare_sleep_schedules(
    environments: list[dict[str, Any]],
    schedules: dict[str, dict[str, float]] | None = None,
    ad_hoc_wakeup_pct: float = 5.0,
) -> dict[str, Any]:
    """Compare fleet savings across multiple off-hours sleep schedules."""
    _parse_environments(environments)
    if schedules is None:
        cand = DEFAULT_SCHEDULES
    else:
        if not isinstance(schedules, dict) or not schedules:
            raise ValueError("schedules must be a non-empty object")
        cand = schedules

    results: list[dict[str, Any]] = []
    for name, cfg in cand.items():
        if not isinstance(cfg, dict):
            raise ValueError(f"schedules.{name} must be an object")
        audit = audit_idle_savings(
            environments=environments,
            active_hours_per_weekday=cfg.get("active_hours_per_weekday", 10.0),
            active_weekdays=cfg.get("active_weekdays", 5.0),
            holidays_per_year=cfg.get("holidays_per_year", 11.0),
            ad_hoc_wakeup_pct=ad_hoc_wakeup_pct,
        )
        results.append(
            {
                "schedule_name": name,
                "target_annual_active_hours": audit["schedule"]["target_annual_active_hours"],
                "monthly_savings_usd": audit["summary"]["monthly_savings_usd"],
                "annual_savings_usd": audit["summary"]["annual_savings_usd"],
                "blended_savings_pct": audit["summary"]["blended_savings_pct"],
            }
        )
    results.sort(key=lambda r: (-r["annual_savings_usd"], r["schedule_name"]))
    return {
        "plugin_id": PLUGIN_ID,
        "schedule_count": len(results),
        "best_savings_schedule": results[0]["schedule_name"],
        "schedules": results,
    }


def calculate_automation_payback(
    environments: list[dict[str, Any]],
    implementation_hours: float = 20.0,
    hourly_rate_usd: float = 120.0,
    monthly_maintenance_usd: float = 100.0,
    active_hours_per_weekday: float = 10.0,
    active_weekdays: float = 5.0,
    holidays_per_year: float = 11.0,
    ad_hoc_wakeup_pct: float = 5.0,
) -> dict[str, Any]:
    """Compute implementation payback days and 12-month ROI for auto-sleep automation."""
    hours = _require_non_negative(implementation_hours, "implementation_hours")
    rate = _require_non_negative(hourly_rate_usd, "hourly_rate_usd")
    maint = _require_non_negative(monthly_maintenance_usd, "monthly_maintenance_usd")
    audit = audit_idle_savings(
        environments=environments,
        active_hours_per_weekday=active_hours_per_weekday,
        active_weekdays=active_weekdays,
        holidays_per_year=holidays_per_year,
        ad_hoc_wakeup_pct=ad_hoc_wakeup_pct,
    )
    upfront = hours * rate
    gross_m = audit["summary"]["monthly_savings_usd"]
    net_m = gross_m - maint
    year_net = net_m * MONTHS_PER_YEAR - upfront
    if upfront == 0.0 and net_m >= 0.0:
        payback_days: float | None = 0.0
    elif net_m > 0.0:
        payback_days = round((upfront / net_m) * 30.0, 1)
    else:
        payback_days = None
    roi_pct = round((year_net / upfront) * 100.0, 2) if upfront > 0.0 else None
    return {
        "plugin_id": PLUGIN_ID,
        "upfront_cost_usd": round(upfront, 2),
        "gross_monthly_savings_usd": round(gross_m, 2),
        "monthly_maintenance_usd": round(maint, 2),
        "net_monthly_savings_usd": round(net_m, 2),
        "payback_days": payback_days,
        "year_1_net_profit_usd": round(year_net, 2),
        "year_1_roi_pct": roi_pct,
    }


def build_rollout_wave_plan(
    environments: list[dict[str, Any]],
    active_hours_per_weekday: float = 10.0,
    active_weekdays: float = 5.0,
    holidays_per_year: float = 11.0,
    ad_hoc_wakeup_pct: float = 5.0,
) -> dict[str, Any]:
    """Group environments into phased rollout waves protecting prod tiers."""
    audit = audit_idle_savings(
        environments=environments,
        active_hours_per_weekday=active_hours_per_weekday,
        active_weekdays=active_weekdays,
        holidays_per_year=holidays_per_year,
        ad_hoc_wakeup_pct=ad_hoc_wakeup_pct,
    )
    waves: dict[str, list[dict[str, Any]]] = {
        "wave_1_quick_wins": [],
        "wave_2_staging_review": [],
        "wave_3_excluded_or_prod": [],
    }
    for row in audit["environments"]:
        if row["status"] != "eligible":
            waves["wave_3_excluded_or_prod"].append(row)
        elif row["tier"] in ("dev", "sandbox", "qa"):
            waves["wave_1_quick_wins"].append(row)
        else:
            waves["wave_2_staging_review"].append(row)

    totals = {
        name: round(sum(item["monthly_savings_usd"] for item in items), 2)
        for name, items in waves.items()
    }
    return {
        "plugin_id": PLUGIN_ID,
        "wave_monthly_savings_usd": totals,
        "waves": waves,
    }


_ENVS_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "required": ["env_id", "monthly_compute_usd"],
        "properties": {
            "env_id": {"type": "string"},
            "tier": {"type": "string", "enum": list(VALID_TIERS)},
            "owner": {"type": "string"},
            "monthly_compute_usd": {"type": "number", "minimum": 0},
            "monthly_storage_usd": {"type": "number", "minimum": 0},
            "always_on_floor_pct": {"type": "number", "minimum": 0, "maximum": 100},
            "current_active_hours_per_week": {"type": "number", "minimum": 0, "maximum": 168},
            "sleep_eligible": {"type": "boolean"},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_idle_savings",
        "description": "Quantify monthly and annual savings from sleeping non-prod environments off-hours.",
        "inputSchema": {
            "type": "object",
            "required": ["environments"],
            "properties": {
                "environments": _ENVS_SCHEMA,
                "active_hours_per_weekday": {"type": "number", "default": 10.0},
                "active_weekdays": {"type": "number", "default": 5.0},
                "holidays_per_year": {"type": "number", "default": 11.0},
                "ad_hoc_wakeup_pct": {"type": "number", "default": 5.0},
            },
        },
    },
    {
        "name": "compare_sleep_schedules",
        "description": "Compare fleet savings across multiple off-hours sleep schedules.",
        "inputSchema": {
            "type": "object",
            "required": ["environments"],
            "properties": {
                "environments": _ENVS_SCHEMA,
                "schedules": {"type": "object"},
                "ad_hoc_wakeup_pct": {"type": "number", "default": 5.0},
            },
        },
    },
    {
        "name": "calculate_automation_payback",
        "description": "Compute payback days and year-1 ROI for auto-sleep automation effort.",
        "inputSchema": {
            "type": "object",
            "required": ["environments"],
            "properties": {
                "environments": _ENVS_SCHEMA,
                "implementation_hours": {"type": "number", "default": 20.0},
                "hourly_rate_usd": {"type": "number", "default": 120.0},
                "monthly_maintenance_usd": {"type": "number", "default": 100.0},
            },
        },
    },
    {
        "name": "build_rollout_wave_plan",
        "description": "Organize environments into phased rollout waves while protecting prod tiers.",
        "inputSchema": {
            "type": "object",
            "required": ["environments"],
            "properties": {
                "environments": _ENVS_SCHEMA,
                "active_hours_per_weekday": {"type": "number", "default": 10.0},
                "active_weekdays": {"type": "number", "default": 5.0},
                "holidays_per_year": {"type": "number", "default": 11.0},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the idle environment audit functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_idle_savings":
        return audit_idle_savings(**args)
    if name == "compare_sleep_schedules":
        return compare_sleep_schedules(**args)
    if name == "calculate_automation_payback":
        return calculate_automation_payback(**args)
    if name == "build_rollout_wave_plan":
        return build_rollout_wave_plan(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Idle Environment & Off-Hours Savings Lab")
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
