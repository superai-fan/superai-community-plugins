"""SLO Error-Budget Burn-Rate Alert Modeler (superai-sla-error-budget).

Pure Python 3.12 standard-library modeler for SLO error budgets, multi-window
multi-burn-rate alert matrices (1h/5m, 6h/30m, 3d/6h), firing evaluation, and
exhaustion projections.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-sla-error-budget"

DEFAULT_BURN_RULES: tuple[dict[str, Any], ...] = (
    {
        "id": "fast_burn_page",
        "severity": "page",
        "long_window_minutes": 60,
        "short_window_minutes": 5,
        "burn_rate": 14.4,
        "budget_consumed_pct": 2.0,
    },
    {
        "id": "medium_burn_page",
        "severity": "page",
        "long_window_minutes": 360,
        "short_window_minutes": 30,
        "burn_rate": 6.0,
        "budget_consumed_pct": 5.0,
    },
    {
        "id": "slow_burn_ticket",
        "severity": "ticket",
        "long_window_minutes": 4320,
        "short_window_minutes": 360,
        "burn_rate": 1.0,
        "budget_consumed_pct": 10.0,
    },
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_error_budget",
        "description": "Compute SLO error budget in minutes and events, consumption ratio, remaining headroom, and release-freeze guidance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slo_target_pct": {"type": "number", "exclusiveMinimum": 0, "maximum": 100, "default": 99.9},
                "window_days": {"type": "integer", "minimum": 1, "maximum": 365, "default": 30},
                "downtime_minutes": {"type": "number", "minimum": 0, "default": 0.0},
                "total_events": {"type": "integer", "minimum": 0, "default": 0},
                "bad_events": {"type": "integer", "minimum": 0, "default": 0},
            },
        },
    },
    {
        "name": "build_burn_rate_matrix",
        "description": "Generate multi-window multi-burn-rate alert thresholds (1h/5m, 6h/30m, 3d/6h) for an SLO target.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slo_target_pct": {"type": "number", "exclusiveMinimum": 0, "maximum": 100, "default": 99.9},
                "window_days": {"type": "integer", "minimum": 1, "maximum": 365, "default": 30},
                "rules": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "evaluate_burn_alerts",
        "description": "Evaluate observed short- and long-window error rates against multi-burn-rate alert rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slo_target_pct": {"type": "number", "exclusiveMinimum": 0, "maximum": 100, "default": 99.9},
                "window_days": {"type": "integer", "minimum": 1, "maximum": 365, "default": 30},
                "observations": {"type": "array", "items": {"type": "object"}},
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["observations"],
        },
    },
    {
        "name": "project_budget_exhaustion",
        "description": "Project hours and days until full error-budget depletion under current observed burn rate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slo_target_pct": {"type": "number", "exclusiveMinimum": 0, "maximum": 100, "default": 99.9},
                "window_days": {"type": "integer", "minimum": 1, "maximum": 365, "default": 30},
                "consumed_budget_pct": {"type": "number", "minimum": 0, "default": 0.0},
                "observed_error_rate_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 0.1},
                "now": {"type": "string", "default": "2026-06-28T12:00:00Z"},
            },
        },
    },
]


def _validate_slo(slo_target_pct: float, window_days: int) -> tuple[float, int, float]:
    slo = float(slo_target_pct)
    days = int(window_days)
    if slo <= 0.0 or slo > 100.0:
        raise ValueError("slo_target_pct must be in (0, 100]")
    if days < 1 or days > 365:
        raise ValueError("window_days must be between 1 and 365")
    error_budget_ratio = (100.0 - slo) / 100.0
    return slo, days, error_budget_ratio


def _parse_iso_utc(raw: str) -> datetime:
    text = str(raw or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_error_budget(
    slo_target_pct: float = 99.9,
    window_days: int = 30,
    downtime_minutes: float = 0.0,
    total_events: int = 0,
    bad_events: int = 0,
) -> dict[str, Any]:
    """Compute SLO error budget in minutes and events with freeze guidance."""
    slo, days, budget_ratio = _validate_slo(slo_target_pct, window_days)
    down = float(downtime_minutes)
    tot_ev = int(total_events)
    bad_ev = int(bad_events)
    if down < 0 or tot_ev < 0 or bad_ev < 0:
        raise ValueError("downtime_minutes, total_events, and bad_events cannot be negative")
    if tot_ev > 0 and bad_ev > tot_ev:
        raise ValueError("bad_events cannot exceed total_events")

    win_minutes = float(days * 1440)
    allowed_minutes = round(win_minutes * budget_ratio, 2)
    remaining_minutes = round(allowed_minutes - down, 2)
    time_consumed_pct = round((down / allowed_minutes * 100.0) if allowed_minutes > 0 else (100.0 if down > 0 else 0.0), 2)

    result: dict[str, Any] = {
        "slo_target_pct": slo,
        "window_days": days,
        "window_minutes": win_minutes,
        "error_budget_ratio_pct": round(budget_ratio * 100.0, 5),
        "allowed_downtime_minutes": allowed_minutes,
        "downtime_minutes": down,
        "remaining_downtime_minutes": remaining_minutes,
        "time_budget_consumed_pct": time_consumed_pct,
        "event_based": None,
    }

    active_consumed = time_consumed_pct
    if tot_ev > 0:
        allowed_bad = round(tot_ev * budget_ratio, 2)
        ev_consumed = round((bad_ev / allowed_bad * 100.0) if allowed_bad > 0 else (100.0 if bad_ev > 0 else 0.0), 2)
        actual_slo = round((tot_ev - bad_ev) / tot_ev * 100.0, 5)
        result["event_based"] = {
            "total_events": tot_ev,
            "bad_events": bad_ev,
            "allowed_bad_events": allowed_bad,
            "remaining_bad_events": round(allowed_bad - bad_ev, 2),
            "event_budget_consumed_pct": ev_consumed,
            "observed_slo_pct": actual_slo,
        }
        active_consumed = max(time_consumed_pct, ev_consumed)

    if active_consumed >= 100.0:
        policy = "freeze_feature_releases"
    elif active_consumed >= 75.0:
        policy = "require_sre_signoff"
    elif active_consumed >= 50.0:
        policy = "heightened_monitoring"
    else:
        policy = "normal_velocity"

    result["effective_consumed_pct"] = active_consumed
    result["budget_exhausted"] = active_consumed >= 100.0
    result["release_policy"] = policy
    return result


def build_burn_rate_matrix(
    slo_target_pct: float = 99.9,
    window_days: int = 30,
    rules: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate multi-window multi-burn-rate alert thresholds for an SLO target."""
    slo, days, budget_ratio = _validate_slo(slo_target_pct, window_days)
    selected = list(rules) if rules else [dict(r) for r in DEFAULT_BURN_RULES]

    matrix: list[dict[str, Any]] = []
    for idx, raw in enumerate(selected):
        rid = str(raw.get("id", f"rule_{idx + 1}")).strip()
        severity = str(raw.get("severity", "page")).strip().lower()
        long_m = int(raw.get("long_window_minutes", 60))
        short_m = int(raw.get("short_window_minutes", 5))
        burn = float(raw.get("burn_rate", 1.0))
        if long_m <= 0 or short_m <= 0 or short_m > long_m or burn <= 0:
            raise ValueError(f"Invalid window or burn_rate in rule {rid!r}")
        err_threshold_pct = round(budget_ratio * burn * 100.0, 5)
        consumed_pct = round((burn * long_m) / (days * 1440.0) * 100.0, 2)
        matrix.append(
            {
                "id": rid,
                "severity": severity,
                "long_window_minutes": long_m,
                "short_window_minutes": short_m,
                "burn_rate": burn,
                "error_rate_threshold_pct": err_threshold_pct,
                "budget_consumed_over_long_window_pct": consumed_pct,
            }
        )

    return {
        "slo_target_pct": slo,
        "window_days": days,
        "base_error_budget_pct": round(budget_ratio * 100.0, 5),
        "rule_count": len(matrix),
        "rules": matrix,
    }


def evaluate_burn_alerts(
    observations: list[dict[str, Any]],
    slo_target_pct: float = 99.9,
    window_days: int = 30,
    rules: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate observed short- and long-window error rates against burn rules."""
    if not isinstance(observations, list):
        raise ValueError("observations must be a list")
    matrix = build_burn_rate_matrix(slo_target_pct=slo_target_pct, window_days=window_days, rules=rules)
    rule_by_id = {r["id"]: r for r in matrix["rules"]}

    firing: list[dict[str, Any]] = []
    ok_rules: list[str] = []

    for idx, obs in enumerate(observations):
        if not isinstance(obs, dict):
            raise ValueError(f"observations[{idx}] must be an object")
        rid = str(obs.get("rule_id", "")).strip()
        if rid not in rule_by_id:
            raise ValueError(f"Unknown rule_id in observations[{idx}]: {rid!r}")
        rule = rule_by_id[rid]
        long_err = float(obs.get("long_window_error_rate_pct", 0.0))
        short_err = float(obs.get("short_window_error_rate_pct", 0.0))
        thresh = rule["error_rate_threshold_pct"]
        triggered = long_err >= thresh and short_err >= thresh

        if triggered:
            firing.append(
                {
                    "rule_id": rid,
                    "severity": rule["severity"],
                    "burn_rate_threshold": rule["burn_rate"],
                    "error_rate_threshold_pct": thresh,
                    "long_window_error_rate_pct": long_err,
                    "short_window_error_rate_pct": short_err,
                }
            )
        else:
            ok_rules.append(rid)

    page_count = sum(1 for a in firing if a["severity"] == "page")
    ticket_count = sum(1 for a in firing if a["severity"] == "ticket")
    return {
        "slo_target_pct": matrix["slo_target_pct"],
        "firing_count": len(firing),
        "page_alert_count": page_count,
        "ticket_alert_count": ticket_count,
        "firing": firing,
        "non_firing_rules": ok_rules,
    }


def project_budget_exhaustion(
    slo_target_pct: float = 99.9,
    window_days: int = 30,
    consumed_budget_pct: float = 0.0,
    observed_error_rate_pct: float = 0.1,
    now: str = "2026-06-28T12:00:00Z",
) -> dict[str, Any]:
    """Project hours and days until full error-budget exhaustion."""
    slo, days, budget_ratio = _validate_slo(slo_target_pct, window_days)
    consumed = float(consumed_budget_pct)
    obs_err_pct = float(observed_error_rate_pct)
    if consumed < 0 or obs_err_pct < 0 or obs_err_pct > 100:
        raise ValueError("consumed_budget_pct must be >= 0 and observed_error_rate_pct in 0..100")

    now_dt = _parse_iso_utc(now)
    remaining_pct = max(0.0, 100.0 - consumed)
    base_err_pct = budget_ratio * 100.0
    burn_rate = round((obs_err_pct / base_err_pct) if base_err_pct > 0 else 0.0, 3)

    if remaining_pct <= 0.0:
        return {
            "slo_target_pct": slo,
            "remaining_budget_pct": 0.0,
            "observed_burn_rate": burn_rate,
            "hours_to_exhaustion": 0.0,
            "days_to_exhaustion": 0.0,
            "projected_exhaustion_at": now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "status": "already_exhausted",
        }

    if burn_rate <= 0.0:
        return {
            "slo_target_pct": slo,
            "remaining_budget_pct": round(remaining_pct, 2),
            "observed_burn_rate": 0.0,
            "hours_to_exhaustion": None,
            "days_to_exhaustion": None,
            "projected_exhaustion_at": None,
            "status": "sustainable",
        }

    total_hours = float(days * 24)
    hours_left = round((remaining_pct / 100.0) * total_hours / burn_rate, 2)
    exhaust_dt = now_dt + timedelta(hours=hours_left)
    status = "critical" if hours_left <= 24 else ("warning" if hours_left <= 168 else "healthy")
    return {
        "slo_target_pct": slo,
        "remaining_budget_pct": round(remaining_pct, 2),
        "observed_burn_rate": burn_rate,
        "hours_to_exhaustion": hours_left,
        "days_to_exhaustion": round(hours_left / 24.0, 2),
        "projected_exhaustion_at": exhaust_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": status,
    }


TOOL_HANDLERS = {
    "compute_error_budget": compute_error_budget,
    "build_burn_rate_matrix": build_burn_rate_matrix,
    "evaluate_burn_alerts": evaluate_burn_alerts,
    "project_budget_exhaustion": project_budget_exhaustion,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SLO Error-Budget Burn-Rate Alert Modeler CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
