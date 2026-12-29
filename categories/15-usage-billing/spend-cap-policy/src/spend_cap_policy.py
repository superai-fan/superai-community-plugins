"""Org/Project AI Spend Cap & Approval Policy (superai-spend-cap-policy).

Pure Python 3.12 stdlib MCP plugin evaluating hierarchical org/team/project
soft and hard AI spend caps, daily velocity throttles, override approvals,
and projected cap exhaustion dates.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-spend-cap-policy"

_ACTION_SEVERITY = {
    "allow": 0,
    "allow_with_warning": 1,
    "throttle": 2,
    "block": 3,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_spend_decision",
        "description": (
            "Evaluate a proposed request cost against hierarchical org, team, and "
            "project soft/hard spend caps, daily velocity caps, and active overrides."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "estimated_cost_usd": {"type": "number", "minimum": 0},
                "scopes": {"type": "array", "items": {"type": "object"}},
                "active_overrides": {"type": "array", "items": {"type": "object"}},
                "now_date": {"type": "string"},
            },
            "required": ["estimated_cost_usd", "scopes"],
        },
    },
    {
        "name": "validate_policy_hierarchy",
        "description": (
            "Validate a multi-level cap policy tree for inverted soft/hard limits, "
            "child caps exceeding parent caps, and negative thresholds."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["policies"],
        },
    },
    {
        "name": "forecast_cap_exhaustion",
        "description": (
            "Forecast remaining runway days and exhaustion date for each spend "
            "cap scope based on current MTD spend and daily burn rate."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scopes": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
            },
            "required": ["scopes"],
        },
    },
    {
        "name": "review_override_request",
        "description": (
            "Assess a temporary cap override request and determine required "
            "approver roles, risk tier, and policy conditions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scope_level": {"type": "string", "enum": ["org", "team", "project"]},
                "scope_id": {"type": "string"},
                "current_hard_cap_usd": {"type": "number", "minimum": 0},
                "requested_extra_usd": {"type": "number", "exclusiveMinimum": 0},
                "duration_days": {"type": "integer", "minimum": 1},
                "justification": {"type": "string"},
            },
            "required": ["scope_level", "scope_id", "current_hard_cap_usd", "requested_extra_usd", "duration_days"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, strict_pos: bool = False) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if strict_pos and out <= 0.0:
        raise ValueError(f"Field '{name}' must be > 0.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    return out


def _parse_date(raw: str | None) -> dt.date:
    if not raw:
        return dt.date(2026, 12, 15)
    try:
        return dt.date.fromisoformat(str(raw).strip()[:10])
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date: {raw!r}") from exc


def evaluate_spend_decision(
    estimated_cost_usd: float,
    scopes: list[dict[str, Any]],
    active_overrides: list[dict[str, Any]] | None = None,
    now_date: str | None = None,
) -> dict[str, Any]:
    """Evaluate allow/warn/throttle/block across all applicable cap scopes."""
    est_cost = _num(estimated_cost_usd, "estimated_cost_usd", minimum=0.0)
    if not isinstance(scopes, list) or not scopes:
        raise ValueError("'scopes' must be a non-empty list.")
    today = _parse_date(now_date)

    # Index active overrides by (level, id)
    override_bonus: dict[tuple[str, str], float] = {}
    for ov in active_overrides or []:
        if not isinstance(ov, dict):
            continue
        exp = _parse_date(ov.get("expires_on")) if ov.get("expires_on") else today
        if exp >= today:
            key = (str(ov.get("level", "")).lower(), str(ov.get("id", "")))
            override_bonus[key] = override_bonus.get(key, 0.0) + _num(ov.get("extra_usd", 0.0), "override.extra_usd", minimum=0.0)

    overall_action = "allow"
    scope_results: list[dict[str, Any]] = []
    reasons: list[str] = []

    for idx, scope in enumerate(scopes):
        if not isinstance(scope, dict):
            raise ValueError(f"scopes[{idx}] must be an object.")
        level = str(scope.get("level", "project")).lower()
        sid = str(scope.get("id", f"scope_{idx}"))
        mtd = _num(scope.get("mtd_spend_usd", 0.0), f"{sid}.mtd_spend_usd", minimum=0.0)
        soft_cap = _num(scope.get("soft_cap_usd", 0.0), f"{sid}.soft_cap_usd", minimum=0.0)
        hard_cap = _num(scope.get("hard_cap_usd", 0.0), f"{sid}.hard_cap_usd", minimum=0.0)
        daily_spend = _num(scope.get("daily_spend_usd", 0.0), f"{sid}.daily_spend_usd", minimum=0.0)
        daily_cap = scope.get("daily_velocity_cap_usd")

        bonus = override_bonus.get((level, sid), 0.0)
        effective_hard = hard_cap + bonus
        projected_mtd = mtd + est_cost
        projected_daily = daily_spend + est_cost

        action = "allow"
        scope_reasons: list[str] = []

        if effective_hard > 0 and projected_mtd > effective_hard:
            action = "block"
            scope_reasons.append(f"projected_mtd ${projected_mtd:.2f} exceeds effective hard cap ${effective_hard:.2f}")
        elif daily_cap is not None and float(daily_cap) > 0 and projected_daily > float(daily_cap):
            action = "throttle"
            scope_reasons.append(f"projected_daily ${projected_daily:.2f} exceeds daily velocity cap ${float(daily_cap):.2f}")
        elif soft_cap > 0 and projected_mtd >= soft_cap:
            action = "allow_with_warning"
            scope_reasons.append(f"projected_mtd ${projected_mtd:.2f} reached soft cap ${soft_cap:.2f}")

        if _ACTION_SEVERITY[action] > _ACTION_SEVERITY[overall_action]:
            overall_action = action
        for r in scope_reasons:
            reasons.append(f"[{level}:{sid}] {r}")

        util_pct = (projected_mtd / effective_hard * 100.0) if effective_hard > 0 else 0.0
        scope_results.append(
            {
                "level": level,
                "id": sid,
                "action": action,
                "projected_mtd_usd": round(projected_mtd, 2),
                "effective_hard_cap_usd": round(effective_hard, 2),
                "override_applied_usd": round(bonus, 2),
                "utilization_after_pct": round(util_pct, 2),
                "reasons": scope_reasons,
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "decision": overall_action,
        "allowed": overall_action in {"allow", "allow_with_warning"},
        "estimated_cost_usd": round(est_cost, 4),
        "reasons": reasons,
        "scopes": scope_results,
    }


def validate_policy_hierarchy(policies: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate parent/child spend cap policy consistency."""
    if not isinstance(policies, list) or not policies:
        raise ValueError("'policies' must be a non-empty list.")

    by_id: dict[str, dict[str, Any]] = {}
    issues: list[dict[str, Any]] = []

    for idx, pol in enumerate(policies):
        if not isinstance(pol, dict) or "id" not in pol:
            raise ValueError(f"policies[{idx}] must include 'id'.")
        pid = str(pol["id"])
        if pid in by_id:
            issues.append({"code": "duplicate_policy_id", "severity": "high", "policy_id": pid})
            continue
        by_id[pid] = pol

        soft = _num(pol.get("soft_cap_usd", 0.0), f"{pid}.soft_cap_usd", minimum=0.0)
        hard = _num(pol.get("hard_cap_usd", 0.0), f"{pid}.hard_cap_usd", minimum=0.0)
        daily = pol.get("daily_velocity_cap_usd")
        if hard > 0 and soft > hard:
            issues.append({"code": "soft_exceeds_hard", "severity": "high", "policy_id": pid, "soft": soft, "hard": hard})
        if daily is not None and hard > 0 and float(daily) > hard:
            issues.append({"code": "daily_exceeds_monthly_hard", "severity": "medium", "policy_id": pid})
        if hard == 0:
            issues.append({"code": "missing_hard_cap", "severity": "medium", "policy_id": pid})

    for pid, pol in by_id.items():
        parent_id = pol.get("parent_id")
        if parent_id is None or str(parent_id).strip() == "":
            continue
        parent_id = str(parent_id)
        if parent_id not in by_id:
            issues.append({"code": "missing_parent", "severity": "high", "policy_id": pid, "parent_id": parent_id})
            continue
        parent = by_id[parent_id]
        child_hard = float(pol.get("hard_cap_usd", 0.0))
        parent_hard = float(parent.get("hard_cap_usd", 0.0))
        if parent_hard > 0 and child_hard > parent_hard:
            issues.append(
                {
                    "code": "child_exceeds_parent_cap",
                    "severity": "high",
                    "policy_id": pid,
                    "parent_id": parent_id,
                    "child_hard": child_hard,
                    "parent_hard": parent_hard,
                }
            )

    return {
        "plugin_id": PLUGIN_ID,
        "policies_checked": len(policies),
        "valid": not any(i["severity"] == "high" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def forecast_cap_exhaustion(
    scopes: list[dict[str, Any]],
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Project runway days and exhaustion date for each spend scope."""
    if not isinstance(scopes, list) or not scopes:
        raise ValueError("'scopes' must be a non-empty list.")
    base_date = _parse_date(as_of_date)

    forecasts: list[dict[str, Any]] = []
    at_risk = 0
    for idx, scope in enumerate(scopes):
        sid = str(scope.get("id", f"scope_{idx}"))
        level = str(scope.get("level", "project")).lower()
        mtd = _num(scope.get("mtd_spend_usd", 0.0), f"{sid}.mtd_spend_usd", minimum=0.0)
        hard = _num(scope.get("hard_cap_usd", 0.0), f"{sid}.hard_cap_usd", minimum=0.0)
        burn = _num(scope.get("daily_burn_rate_usd", 0.0), f"{sid}.daily_burn_rate_usd", minimum=0.0)
        remaining = max(0.0, hard - mtd)

        if hard == 0:
            runway_days = None
            exhaust_date = None
            status = "uncapped"
        elif mtd >= hard:
            runway_days = 0.0
            exhaust_date = base_date.isoformat()
            status = "exhausted"
            at_risk += 1
        elif burn <= 0:
            runway_days = None
            exhaust_date = None
            status = "idle"
        else:
            runway_days = remaining / burn
            exhaust_date = (base_date + dt.timedelta(days=int(math.floor(runway_days)))).isoformat()
            status = "critical" if runway_days <= 3.0 else ("watch" if runway_days <= 10.0 else "healthy")
            if status in {"critical", "watch"}:
                at_risk += 1

        forecasts.append(
            {
                "level": level,
                "id": sid,
                "remaining_usd": round(remaining, 2),
                "daily_burn_rate_usd": round(burn, 2),
                "runway_days": round(runway_days, 2) if runway_days is not None else None,
                "projected_exhaustion_date": exhaust_date,
                "status": status,
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "as_of_date": base_date.isoformat(),
        "scopes_at_risk": at_risk,
        "forecasts": forecasts,
    }


def review_override_request(
    scope_level: str,
    scope_id: str,
    current_hard_cap_usd: float,
    requested_extra_usd: float,
    duration_days: int,
    justification: str = "",
) -> dict[str, Any]:
    """Classify override risk and determine required approver roles."""
    level = scope_level.lower().strip()
    if level not in {"org", "team", "project"}:
        raise ValueError(f"Unsupported scope_level: {scope_level!r}.")
    cap = _num(current_hard_cap_usd, "current_hard_cap_usd", minimum=0.0)
    extra = _num(requested_extra_usd, "requested_extra_usd", strict_pos=True)
    days = int(_num(duration_days, "duration_days", minimum=1))

    increase_ratio = (extra / cap) if cap > 0 else 1.0
    if level == "org" or extra >= 5000.0 or increase_ratio >= 0.5 or days > 14:
        risk_tier = "high"
        approvers = ["finops_lead", "vp_engineering"]
    elif extra >= 1000.0 or increase_ratio >= 0.2 or days > 7:
        risk_tier = "medium"
        approvers = ["engineering_manager", "finops_lead"]
    else:
        risk_tier = "low"
        approvers = ["team_lead"]

    notes: list[str] = []
    if len(justification.strip()) < 10:
        notes.append("Justification is brief; require detailed incident or launch context before approval.")
    if days > 30:
        notes.append("Duration exceeds 30 days; consider updating the base monthly cap instead of a temporary override.")

    return {
        "plugin_id": PLUGIN_ID,
        "scope_level": level,
        "scope_id": str(scope_id),
        "requested_extra_usd": round(extra, 2),
        "cap_increase_pct": round(increase_ratio * 100.0, 2),
        "duration_days": days,
        "risk_tier": risk_tier,
        "required_approvers": approvers,
        "review_notes": notes,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "evaluate_spend_decision":
        return evaluate_spend_decision(
            estimated_cost_usd=args.get("estimated_cost_usd", 0),
            scopes=args.get("scopes", []),
            active_overrides=args.get("active_overrides"),
            now_date=args.get("now_date"),
        )
    if name == "validate_policy_hierarchy":
        return validate_policy_hierarchy(policies=args.get("policies", []))
    if name == "forecast_cap_exhaustion":
        return forecast_cap_exhaustion(scopes=args.get("scopes", []), as_of_date=args.get("as_of_date"))
    if name == "review_override_request":
        return review_override_request(
            scope_level=str(args.get("scope_level", "project")),
            scope_id=str(args.get("scope_id", "")),
            current_hard_cap_usd=args.get("current_hard_cap_usd", 0),
            requested_extra_usd=args.get("requested_extra_usd", 0),
            duration_days=int(args.get("duration_days", 1)),
            justification=str(args.get("justification", "")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Org/Project AI Spend Cap & Approval Policy CLI")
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
