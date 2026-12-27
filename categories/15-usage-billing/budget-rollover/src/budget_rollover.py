"""Quarterly Credit Pool & Rollover Simulator (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-budget-rollover"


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


def _parse_quarters(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("quarters must be a non-empty list")
    parsed: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"quarters[{idx}] must be an object")
        label = str(entry.get("quarter", f"Q{idx + 1}")).strip() or f"Q{idx + 1}"
        alloc = _require_non_negative(entry.get("allocation_usd", 0.0), f"quarters[{idx}].allocation_usd")
        spend = _require_non_negative(entry.get("actual_spend_usd", 0.0), f"quarters[{idx}].actual_spend_usd")
        parsed.append({"quarter": label, "allocation_usd": alloc, "actual_spend_usd": spend})
    return parsed


def simulate_quarterly_rollover(
    quarters: list[dict[str, Any]],
    rollover_pct: float = 50.0,
    max_carry_pct_of_next: float = 25.0,
    expire_at_year_end: bool = True,
) -> dict[str, Any]:
    """Simulate quarterly budget carry-over caps, expirations, and overspend."""
    items = _parse_quarters(quarters)
    roll_frac = _require_pct(rollover_pct, "rollover_pct", 100.0) / 100.0
    cap_frac = _require_pct(max_carry_pct_of_next, "max_carry_pct_of_next", 100.0) / 100.0

    carry_in = 0.0
    schedule: list[dict[str, Any]] = []
    total_alloc = 0.0
    total_spend = 0.0
    total_expired = 0.0
    total_overspend = 0.0

    for idx, q in enumerate(items):
        alloc = q["allocation_usd"]
        spend = q["actual_spend_usd"]
        available = alloc + carry_in
        remaining = max(0.0, available - spend)
        overspend = max(0.0, spend - available)
        is_last = idx == len(items) - 1

        if is_last and expire_at_year_end:
            carry_out = 0.0
            expired = remaining
        else:
            next_alloc = items[idx + 1]["allocation_usd"] if not is_last else alloc
            cap_limit = next_alloc * cap_frac
            eligible_carry = remaining * roll_frac
            carry_out = min(eligible_carry, cap_limit)
            expired = max(0.0, remaining - carry_out)

        total_alloc += alloc
        total_spend += spend
        total_expired += expired
        total_overspend += overspend
        util_pct = round((spend / available) * 100.0, 2) if available > 0.0 else 0.0

        schedule.append(
            {
                "quarter": q["quarter"],
                "allocation_usd": round(alloc, 2),
                "carry_in_usd": round(carry_in, 2),
                "available_usd": round(available, 2),
                "actual_spend_usd": round(spend, 2),
                "utilization_pct": util_pct,
                "remaining_usd": round(remaining, 2),
                "carry_out_usd": round(carry_out, 2),
                "expired_usd": round(expired, 2),
                "overspend_usd": round(overspend, 2),
            }
        )
        carry_in = carry_out

    net_util = round((total_spend / total_alloc) * 100.0, 2) if total_alloc > 0.0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "policy": {
            "rollover_pct": round(roll_frac * 100.0, 2),
            "max_carry_pct_of_next": round(cap_frac * 100.0, 2),
            "expire_at_year_end": expire_at_year_end,
        },
        "summary": {
            "total_allocation_usd": round(total_alloc, 2),
            "total_spend_usd": round(total_spend, 2),
            "total_expired_usd": round(total_expired, 2),
            "total_overspend_usd": round(total_overspend, 2),
            "ending_carry_usd": round(carry_in, 2),
            "net_utilization_pct": net_util,
        },
        "schedule": schedule,
    }


def plan_cross_team_transfers(
    teams: list[dict[str, Any]],
    donor_reserve_pct: float = 10.0,
) -> dict[str, Any]:
    """Match under-spending donor teams to projected over-budget recipients."""
    if not isinstance(teams, list) or not teams:
        raise ValueError("teams must be a non-empty list")
    reserve_frac = _require_pct(donor_reserve_pct, "donor_reserve_pct", 100.0) / 100.0

    donors: list[list[Any]] = []
    recipients: list[list[Any]] = []
    seen: set[str] = set()
    total_budget = 0.0
    total_projected = 0.0

    for idx, entry in enumerate(teams):
        if not isinstance(entry, dict):
            raise ValueError(f"teams[{idx}] must be an object")
        tid = str(entry.get("team_id", "")).strip()
        if not tid:
            raise ValueError(f"teams[{idx}].team_id is required")
        if tid in seen:
            raise ValueError(f"Duplicate team_id: {tid}")
        seen.add(tid)
        budget = _require_non_negative(entry.get("budget_usd", 0.0), f"teams[{idx}].budget_usd")
        proj = _require_non_negative(entry.get("projected_spend_usd", 0.0), f"teams[{idx}].projected_spend_usd")
        total_budget += budget
        total_projected += proj
        if proj > budget:
            recipients.append([tid, proj - budget])
        elif budget > proj:
            surplus = budget - proj
            reserve = budget * reserve_frac
            transferable = max(0.0, surplus - reserve)
            if transferable > 0.0:
                donors.append([tid, transferable])

    donors.sort(key=lambda item: (-item[1], item[0]))
    recipients.sort(key=lambda item: (-item[1], item[0]))

    transfers: list[dict[str, Any]] = []
    d_idx = 0
    r_idx = 0
    transferred_total = 0.0
    while d_idx < len(donors) and r_idx < len(recipients):
        d_id, d_avail = donors[d_idx]
        r_id, r_need = recipients[r_idx]
        amt = min(d_avail, r_need)
        if amt > 0.01:
            transfers.append(
                {
                    "from_team": d_id,
                    "to_team": r_id,
                    "amount_usd": round(amt, 2),
                }
            )
            transferred_total += amt
        donors[d_idx][1] = d_avail - amt
        recipients[r_idx][1] = r_need - amt
        if donors[d_idx][1] <= 0.01:
            d_idx += 1
        if recipients[r_idx][1] <= 0.01:
            r_idx += 1

    uncovered_deficit = sum(max(0.0, item[1]) for item in recipients)
    remaining_surplus = sum(max(0.0, item[1]) for item in donors)

    return {
        "plugin_id": PLUGIN_ID,
        "total_budget_usd": round(total_budget, 2),
        "total_projected_spend_usd": round(total_projected, 2),
        "total_transferred_usd": round(transferred_total, 2),
        "uncovered_deficit_usd": round(uncovered_deficit, 2),
        "remaining_transferable_surplus_usd": round(remaining_surplus, 2),
        "transfers": transfers,
    }


def audit_expiry_alerts(
    pools: list[dict[str, Any]],
    days_remaining_in_quarter: int = 20,
    critical_expiry_usd: float = 2000.0,
) -> dict[str, Any]:
    """Flag expiring credit pools and compute daily burn needed to utilize them."""
    if not isinstance(pools, list) or not pools:
        raise ValueError("pools must be a non-empty list")
    if isinstance(days_remaining_in_quarter, bool) or not isinstance(days_remaining_in_quarter, int) or days_remaining_in_quarter < 0:
        raise ValueError("days_remaining_in_quarter must be a non-negative integer")
    crit_usd = _require_non_negative(critical_expiry_usd, "critical_expiry_usd")

    alerts: list[dict[str, Any]] = []
    total_at_risk = 0.0
    for idx, entry in enumerate(pools):
        if not isinstance(entry, dict):
            raise ValueError(f"pools[{idx}] must be an object")
        pid = str(entry.get("pool_id", f"pool-{idx}")).strip() or f"pool-{idx}"
        balance = _require_non_negative(entry.get("remaining_usd", 0.0), f"pools[{idx}].remaining_usd")
        daily_burn = _require_non_negative(entry.get("current_daily_burn_usd", 0.0), f"pools[{idx}].current_daily_burn_usd")
        projected_use = daily_burn * days_remaining_in_quarter
        at_risk = max(0.0, balance - projected_use)
        req_daily = (balance / days_remaining_in_quarter) if days_remaining_in_quarter > 0 else balance
        total_at_risk += at_risk

        if at_risk >= crit_usd or (at_risk > 0.0 and days_remaining_in_quarter <= 7):
            severity = "critical"
        elif at_risk > 0.0 and (at_risk / max(balance, 1.0)) >= 0.25:
            severity = "warning"
        elif at_risk > 0.0:
            severity = "watch"
        else:
            severity = "ok"

        alerts.append(
            {
                "pool_id": pid,
                "remaining_usd": round(balance, 2),
                "projected_use_usd": round(projected_use, 2),
                "projected_expiry_usd": round(at_risk, 2),
                "required_daily_burn_usd": round(req_daily, 2),
                "current_daily_burn_usd": round(daily_burn, 2),
                "severity": severity,
            }
        )
    alerts.sort(key=lambda a: (-a["projected_expiry_usd"], a["pool_id"]))
    return {
        "plugin_id": PLUGIN_ID,
        "days_remaining_in_quarter": days_remaining_in_quarter,
        "total_projected_expiry_usd": round(total_at_risk, 2),
        "alerts": alerts,
    }


def compare_rollover_policies(
    quarters: list[dict[str, Any]],
    candidate_policies: list[dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Compare multiple rollover percentage and cap policies on the same spend history."""
    _parse_quarters(quarters)
    if candidate_policies is None:
        policies = [
            {"rollover_pct": 0.0, "max_carry_pct_of_next": 0.0},
            {"rollover_pct": 50.0, "max_carry_pct_of_next": 25.0},
            {"rollover_pct": 100.0, "max_carry_pct_of_next": 50.0},
            {"rollover_pct": 100.0, "max_carry_pct_of_next": 100.0},
        ]
    else:
        if not isinstance(candidate_policies, list) or not candidate_policies:
            raise ValueError("candidate_policies must be a non-empty list")
        policies = candidate_policies

    rows: list[dict[str, Any]] = []
    for idx, pol in enumerate(policies):
        if not isinstance(pol, dict):
            raise ValueError(f"candidate_policies[{idx}] must be an object")
        sim = simulate_quarterly_rollover(
            quarters=quarters,
            rollover_pct=pol.get("rollover_pct", 50.0),
            max_carry_pct_of_next=pol.get("max_carry_pct_of_next", 25.0),
        )
        rows.append(
            {
                "rollover_pct": sim["policy"]["rollover_pct"],
                "max_carry_pct_of_next": sim["policy"]["max_carry_pct_of_next"],
                "total_expired_usd": sim["summary"]["total_expired_usd"],
                "total_overspend_usd": sim["summary"]["total_overspend_usd"],
                "combined_inefficiency_usd": round(
                    sim["summary"]["total_expired_usd"] + sim["summary"]["total_overspend_usd"], 2
                ),
            }
        )
    best = min(rows, key=lambda r: (r["combined_inefficiency_usd"], r["total_overspend_usd"]))
    return {
        "plugin_id": PLUGIN_ID,
        "policy_count": len(rows),
        "recommended_policy": best,
        "results": rows,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_quarterly_rollover",
        "description": "Simulate quarterly credit carry-over caps, expirations, and overspends.",
        "inputSchema": {
            "type": "object",
            "required": ["quarters"],
            "properties": {
                "quarters": {"type": "array", "minItems": 1},
                "rollover_pct": {"type": "number", "default": 50.0},
                "max_carry_pct_of_next": {"type": "number", "default": 25.0},
                "expire_at_year_end": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "plan_cross_team_transfers",
        "description": "Match under-spending donor teams to projected over-budget recipients.",
        "inputSchema": {
            "type": "object",
            "required": ["teams"],
            "properties": {
                "teams": {"type": "array", "minItems": 1},
                "donor_reserve_pct": {"type": "number", "default": 10.0},
            },
        },
    },
    {
        "name": "audit_expiry_alerts",
        "description": "Audit expiring credit pools and compute daily burn required before quarter end.",
        "inputSchema": {
            "type": "object",
            "required": ["pools"],
            "properties": {
                "pools": {"type": "array", "minItems": 1},
                "days_remaining_in_quarter": {"type": "integer", "default": 20},
                "critical_expiry_usd": {"type": "number", "default": 2000.0},
            },
        },
    },
    {
        "name": "compare_rollover_policies",
        "description": "Compare rollover percentage and cap policies to minimize waste and overspend.",
        "inputSchema": {
            "type": "object",
            "required": ["quarters"],
            "properties": {
                "quarters": {"type": "array", "minItems": 1},
                "candidate_policies": {"type": "array"},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the budget rollover simulator functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "simulate_quarterly_rollover":
        return simulate_quarterly_rollover(**args)
    if name == "plan_cross_team_transfers":
        return plan_cross_team_transfers(**args)
    if name == "audit_expiry_alerts":
        return audit_expiry_alerts(**args)
    if name == "compare_rollover_policies":
        return compare_rollover_policies(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Quarterly Credit Pool & Rollover Simulator")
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
