"""Metered Overage, Soft-Cap & Grace Modeler (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from typing import Any

PLUGIN_ID = "superai-saas-overage-sim"

POLICY_MODES = ("strict_overage", "soft_cap_upgrade", "hard_cap", "grace_buffer")


@dataclass(frozen=True)
class AccountUsage:
    """Validated account subscription and metered usage profile."""

    account_id: str
    base_fee_usd: float
    included_units: float
    actual_units: float
    upgrade_plan_fee_usd: float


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


def _parse_accounts(raw: Any) -> list[AccountUsage]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("accounts must be a non-empty list")
    parsed: list[AccountUsage] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"accounts[{idx}] must be an object")
        acc_id = str(entry.get("account_id", "")).strip()
        if not acc_id:
            raise ValueError(f"accounts[{idx}].account_id is required")
        if acc_id in seen:
            raise ValueError(f"Duplicate account_id: {acc_id}")
        seen.add(acc_id)
        base_fee = _require_non_negative(entry.get("base_fee_usd", 0.0), f"accounts[{idx}].base_fee_usd")
        inc = _require_non_negative(entry.get("included_units", 0.0), f"accounts[{idx}].included_units")
        actual = _require_non_negative(entry.get("actual_units", 0.0), f"accounts[{idx}].actual_units")
        raw_up = entry.get("upgrade_plan_fee_usd")
        upgrade_fee = (
            _require_non_negative(raw_up, f"accounts[{idx}].upgrade_plan_fee_usd")
            if raw_up is not None
            else base_fee * 2.0
        )
        parsed.append(
            AccountUsage(
                account_id=acc_id,
                base_fee_usd=base_fee,
                included_units=inc,
                actual_units=actual,
                upgrade_plan_fee_usd=upgrade_fee,
            )
        )
    return parsed


def simulate_overage_policy(
    accounts: list[dict[str, Any]],
    policy_mode: str = "strict_overage",
    overage_unit_price_usd: float = 0.12,
    grace_allowance_pct: float = 10.0,
    soft_cap_conversion_pct: float = 35.0,
    bill_shock_ratio: float = 1.5,
    shock_churn_rate_pct: float = 18.0,
    hard_cap_churn_rate_pct: float = 12.0,
    unit_cogs_usd: float = 0.03,
) -> dict[str, Any]:
    """Simulate net revenue, COGS, waived grace fees, upgrades, and churn for a policy."""
    if policy_mode not in POLICY_MODES:
        raise ValueError(f"policy_mode must be one of {POLICY_MODES}")
    records = _parse_accounts(accounts)
    o_price = _require_non_negative(overage_unit_price_usd, "overage_unit_price_usd")
    grace_pct = _require_pct(grace_allowance_pct, "grace_allowance_pct", 200.0)
    conv_prob = _require_pct(soft_cap_conversion_pct, "soft_cap_conversion_pct", 100.0) / 100.0
    shock_ratio = _require_non_negative(bill_shock_ratio, "bill_shock_ratio")
    shock_churn = _require_pct(shock_churn_rate_pct, "shock_churn_rate_pct", 100.0) / 100.0
    hard_churn = _require_pct(hard_cap_churn_rate_pct, "hard_cap_churn_rate_pct", 100.0) / 100.0
    u_cogs = _require_non_negative(unit_cogs_usd, "unit_cogs_usd")

    base_total = 0.0
    overage_total = 0.0
    upgrade_lift = 0.0
    waived_grace = 0.0
    churn_loss = 0.0
    cogs_total = 0.0
    shock_count = 0
    overage_accounts = 0

    for acc in records:
        base_total += acc.base_fee_usd
        raw_over_units = max(0.0, acc.actual_units - acc.included_units)
        if raw_over_units > 0.0:
            overage_accounts += 1
        billed_units = acc.actual_units
        acc_overage = 0.0
        acc_upgrade = 0.0
        acc_waived = 0.0
        acc_churn = 0.0

        if policy_mode == "strict_overage":
            acc_overage = raw_over_units * o_price
        elif policy_mode == "hard_cap":
            billed_units = min(acc.actual_units, acc.included_units)
            if raw_over_units > 0.0:
                acc_churn = acc.base_fee_usd * hard_churn
        elif policy_mode == "grace_buffer":
            grace_units = acc.included_units * (grace_pct / 100.0)
            billable_over = max(0.0, raw_over_units - grace_units)
            acc_overage = billable_over * o_price
            acc_waived = min(raw_over_units, grace_units) * o_price
        else:
            # soft_cap_upgrade: fraction converts to higher tier, remainder pays capped overage
            if raw_over_units > 0.0:
                up_delta = max(0.0, acc.upgrade_plan_fee_usd - acc.base_fee_usd)
                acc_upgrade = conv_prob * up_delta
                acc_overage = (1.0 - conv_prob) * raw_over_units * o_price * 0.75

        projected_bill = acc.base_fee_usd + acc_overage + acc_upgrade
        is_shock = acc.base_fee_usd > 0.0 and (projected_bill / acc.base_fee_usd) >= shock_ratio
        if is_shock:
            shock_count += 1
            if policy_mode == "strict_overage":
                acc_churn += projected_bill * shock_churn
            elif policy_mode == "grace_buffer":
                acc_churn += projected_bill * (shock_churn * 0.55)
            elif policy_mode == "soft_cap_upgrade":
                acc_churn += projected_bill * (shock_churn * 0.45)

        overage_total += acc_overage
        upgrade_lift += acc_upgrade
        waived_grace += acc_waived
        churn_loss += acc_churn
        cogs_total += billed_units * u_cogs

    gross_rev = base_total + overage_total + upgrade_lift
    net_rev = gross_rev - churn_loss
    net_profit = net_rev - cogs_total
    margin_pct = round((net_profit / net_rev) * 100.0, 2) if net_rev > 0.0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "policy_mode": policy_mode,
        "account_count": len(records),
        "overage_accounts": overage_accounts,
        "shock_accounts": shock_count,
        "base_mrr_usd": round(base_total, 2),
        "overage_revenue_usd": round(overage_total, 2),
        "upgrade_lift_usd": round(upgrade_lift, 2),
        "waived_grace_usd": round(waived_grace, 2),
        "expected_churn_loss_usd": round(churn_loss, 2),
        "gross_revenue_usd": round(gross_rev, 2),
        "net_revenue_usd": round(net_rev, 2),
        "total_cogs_usd": round(cogs_total, 2),
        "net_gross_profit_usd": round(net_profit, 2),
        "net_margin_pct": margin_pct,
    }


def compare_overage_policies(
    accounts: list[dict[str, Any]],
    overage_unit_price_usd: float = 0.12,
    grace_allowance_pct: float = 10.0,
    soft_cap_conversion_pct: float = 35.0,
    bill_shock_ratio: float = 1.5,
    shock_churn_rate_pct: float = 18.0,
    hard_cap_churn_rate_pct: float = 12.0,
    unit_cogs_usd: float = 0.03,
) -> dict[str, Any]:
    """Compare all four overage policies side-by-side on the same cohort."""
    results = [
        simulate_overage_policy(
            accounts=accounts,
            policy_mode=mode,
            overage_unit_price_usd=overage_unit_price_usd,
            grace_allowance_pct=grace_allowance_pct,
            soft_cap_conversion_pct=soft_cap_conversion_pct,
            bill_shock_ratio=bill_shock_ratio,
            shock_churn_rate_pct=shock_churn_rate_pct,
            hard_cap_churn_rate_pct=hard_cap_churn_rate_pct,
            unit_cogs_usd=unit_cogs_usd,
        )
        for mode in POLICY_MODES
    ]
    best_net_rev = max(results, key=lambda r: r["net_revenue_usd"])["policy_mode"]
    best_profit = max(results, key=lambda r: r["net_gross_profit_usd"])["policy_mode"]
    lowest_shock = min(results, key=lambda r: (r["shock_accounts"], r["expected_churn_loss_usd"]))["policy_mode"]
    return {
        "plugin_id": PLUGIN_ID,
        "account_count": len(accounts),
        "winners": {
            "highest_net_revenue": best_net_rev,
            "highest_net_profit": best_profit,
            "lowest_bill_shock": lowest_shock,
        },
        "policies": results,
    }


def sweep_grace_allowance(
    accounts: list[dict[str, Any]],
    allowance_pcts: list[float] | None = None,
    overage_unit_price_usd: float = 0.12,
    bill_shock_ratio: float = 1.5,
    shock_churn_rate_pct: float = 18.0,
    unit_cogs_usd: float = 0.03,
) -> dict[str, Any]:
    """Sweep grace-period allowance percentages to find optimal waived vs retained balance."""
    _parse_accounts(accounts)
    if allowance_pcts is None:
        pcts = [0.0, 5.0, 10.0, 20.0, 30.0]
    else:
        if not isinstance(allowance_pcts, list) or not allowance_pcts:
            raise ValueError("allowance_pcts must be a non-empty list")
        pcts = [_require_pct(v, "allowance_pcts[]", 200.0) for v in allowance_pcts]

    rows: list[dict[str, Any]] = []
    for pct in pcts:
        sim = simulate_overage_policy(
            accounts=accounts,
            policy_mode="grace_buffer",
            overage_unit_price_usd=overage_unit_price_usd,
            grace_allowance_pct=pct,
            bill_shock_ratio=bill_shock_ratio,
            shock_churn_rate_pct=shock_churn_rate_pct,
            unit_cogs_usd=unit_cogs_usd,
        )
        rows.append(
            {
                "grace_allowance_pct": pct,
                "waived_grace_usd": sim["waived_grace_usd"],
                "shock_accounts": sim["shock_accounts"],
                "expected_churn_loss_usd": sim["expected_churn_loss_usd"],
                "net_revenue_usd": sim["net_revenue_usd"],
                "net_gross_profit_usd": sim["net_gross_profit_usd"],
            }
        )
    best = max(rows, key=lambda r: (r["net_gross_profit_usd"], -r["shock_accounts"]))
    return {
        "plugin_id": PLUGIN_ID,
        "recommended_grace_pct": best["grace_allowance_pct"],
        "sweep": rows,
    }


def flag_bill_shock_accounts(
    accounts: list[dict[str, Any]],
    overage_unit_price_usd: float = 0.12,
    bill_shock_ratio: float = 1.5,
) -> dict[str, Any]:
    """Rank accounts by projected overage bill-shock multiple with outreach advice."""
    records = _parse_accounts(accounts)
    o_price = _require_non_negative(overage_unit_price_usd, "overage_unit_price_usd")
    ratio_thresh = _require_non_negative(bill_shock_ratio, "bill_shock_ratio")

    flagged: list[dict[str, Any]] = []
    for acc in records:
        over_units = max(0.0, acc.actual_units - acc.included_units)
        over_usd = over_units * o_price
        total_bill = acc.base_fee_usd + over_usd
        multiple = (total_bill / acc.base_fee_usd) if acc.base_fee_usd > 0.0 else (2.0 if over_usd > 0.0 else 1.0)
        if multiple < ratio_thresh:
            continue
        if total_bill >= acc.upgrade_plan_fee_usd:
            action = "offer_tier_upgrade_with_retro_credit"
        elif multiple >= ratio_thresh * 1.5:
            action = "apply_one_time_grace_and_alert"
        else:
            action = "send_proactive_usage_warning"
        flagged.append(
            {
                "account_id": acc.account_id,
                "base_fee_usd": round(acc.base_fee_usd, 2),
                "overage_units": round(over_units, 2),
                "overage_usd": round(over_usd, 2),
                "projected_bill_usd": round(total_bill, 2),
                "bill_multiple": round(multiple, 2),
                "recommended_action": action,
            }
        )
    flagged.sort(key=lambda f: (-f["bill_multiple"], -f["overage_usd"], f["account_id"]))
    return {
        "plugin_id": PLUGIN_ID,
        "account_count": len(records),
        "flagged_count": len(flagged),
        "accounts": flagged,
    }


_ACCOUNTS_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "required": ["account_id", "base_fee_usd", "included_units", "actual_units"],
        "properties": {
            "account_id": {"type": "string"},
            "base_fee_usd": {"type": "number", "minimum": 0},
            "included_units": {"type": "number", "minimum": 0},
            "actual_units": {"type": "number", "minimum": 0},
            "upgrade_plan_fee_usd": {"type": "number", "minimum": 0},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_overage_policy",
        "description": "Simulate net revenue, waived grace fees, upgrades, and churn for one overage policy.",
        "inputSchema": {
            "type": "object",
            "required": ["accounts"],
            "properties": {
                "accounts": _ACCOUNTS_SCHEMA,
                "policy_mode": {"type": "string", "enum": list(POLICY_MODES), "default": "strict_overage"},
                "overage_unit_price_usd": {"type": "number", "default": 0.12},
                "grace_allowance_pct": {"type": "number", "default": 10.0},
                "soft_cap_conversion_pct": {"type": "number", "default": 35.0},
                "bill_shock_ratio": {"type": "number", "default": 1.5},
            },
        },
    },
    {
        "name": "compare_overage_policies",
        "description": "Compare strict_overage, soft_cap_upgrade, hard_cap, and grace_buffer side by side.",
        "inputSchema": {
            "type": "object",
            "required": ["accounts"],
            "properties": {
                "accounts": _ACCOUNTS_SCHEMA,
                "overage_unit_price_usd": {"type": "number", "default": 0.12},
                "grace_allowance_pct": {"type": "number", "default": 10.0},
                "soft_cap_conversion_pct": {"type": "number", "default": 35.0},
            },
        },
    },
    {
        "name": "sweep_grace_allowance",
        "description": "Sweep grace buffer percentages to optimize net profit vs bill shock.",
        "inputSchema": {
            "type": "object",
            "required": ["accounts"],
            "properties": {
                "accounts": _ACCOUNTS_SCHEMA,
                "allowance_pcts": {"type": "array", "items": {"type": "number"}},
                "overage_unit_price_usd": {"type": "number", "default": 0.12},
            },
        },
    },
    {
        "name": "flag_bill_shock_accounts",
        "description": "Rank accounts exceeding the bill-shock multiple with proactive outreach actions.",
        "inputSchema": {
            "type": "object",
            "required": ["accounts"],
            "properties": {
                "accounts": _ACCOUNTS_SCHEMA,
                "overage_unit_price_usd": {"type": "number", "default": 0.12},
                "bill_shock_ratio": {"type": "number", "default": 1.5},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the overage simulator functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "simulate_overage_policy":
        return simulate_overage_policy(**args)
    if name == "compare_overage_policies":
        return compare_overage_policies(**args)
    if name == "sweep_grace_allowance":
        return sweep_grace_allowance(**args)
    if name == "flag_bill_shock_accounts":
        return flag_bill_shock_accounts(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Metered Overage, Soft-Cap & Grace Modeler")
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
