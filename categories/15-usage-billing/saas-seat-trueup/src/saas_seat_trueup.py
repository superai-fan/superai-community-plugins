"""Annual Enterprise Seat True-Up Calculator (pure Python 3.12 stdlib, Decimal-exact)."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

PLUGIN_ID = "superai-saas-seat-trueup"

BILLING_METHODS = ("high_water_mark", "average_monthly", "ending_seats")
CENT = Decimal("0.01")


def _to_decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} must be a valid decimal value")
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field} must be a valid decimal value") from exc
    if not dec.is_finite() or dec < Decimal("0"):
        raise ValueError(f"{field} must be a finite non-negative decimal")
    return dec


def _q2(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _parse_seat_series(raw: Any) -> list[int]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("monthly_active_seats must be a non-empty list")
    out: list[int] = []
    for idx, val in enumerate(raw):
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            raise ValueError(f"monthly_active_seats[{idx}] must be a non-negative integer")
        out.append(val)
    return out


def _effective_overage_seats(committed: int, series: list[int], method: str) -> tuple[Decimal, Decimal]:
    """Return (basis_seats, overage_seats_above_committed)."""
    if method == "high_water_mark":
        basis = Decimal(max(series))
    elif method == "ending_seats":
        basis = Decimal(series[-1])
    else:
        basis = Decimal(sum(series)) / Decimal(len(series))
    overage = max(Decimal("0"), basis - Decimal(committed))
    return basis, overage


def _tiered_overage_charge(overage_seats: Decimal, base_price: Decimal, tiers: list[dict[str, Any]] | None) -> Decimal:
    if overage_seats <= Decimal("0"):
        return Decimal("0.00")
    if tiers is None:
        return overage_seats * base_price
    if not isinstance(tiers, list) or not tiers:
        raise ValueError("overage_tiers must be a non-empty list")
    remaining = overage_seats
    total = Decimal("0")
    prev_up_to = Decimal("0")
    for idx, tier in enumerate(tiers):
        if not isinstance(tier, dict):
            raise ValueError(f"overage_tiers[{idx}] must be an object")
        unit_p = _to_decimal(tier.get("unit_price"), f"overage_tiers[{idx}].unit_price")
        up_to_raw = tier.get("up_to_seats")
        if up_to_raw is None:
            total += remaining * unit_p
            remaining = Decimal("0")
            break
        up_to = _to_decimal(up_to_raw, f"overage_tiers[{idx}].up_to_seats")
        if up_to <= prev_up_to:
            raise ValueError("overage_tiers.up_to_seats must be strictly increasing")
        band = min(remaining, up_to - prev_up_to)
        total += band * unit_p
        remaining -= band
        prev_up_to = up_to
        if remaining <= Decimal("0"):
            break
    if remaining > Decimal("0"):
        total += remaining * base_price
    return total


def calculate_seat_trueup(
    committed_seats: int,
    monthly_active_seats: list[int],
    annual_seat_price: str | float | int,
    billing_method: str = "high_water_mark",
    overage_multiplier: str | float | int = "1.0",
    volume_rebate_pct: str | float | int = "0.0",
    grace_seats: int = 0,
    allow_credit_below_commit: bool = False,
    overage_tiers: list[dict[str, Any]] | None = None,
    currency: str = "USD",
) -> dict[str, Any]:
    """Calculate exact enterprise seat true-up charge, rebate, and credit memo."""
    if billing_method not in BILLING_METHODS:
        raise ValueError(f"billing_method must be one of {BILLING_METHODS}")
    if isinstance(committed_seats, bool) or not isinstance(committed_seats, int) or committed_seats < 0:
        raise ValueError("committed_seats must be a non-negative integer")
    if isinstance(grace_seats, bool) or not isinstance(grace_seats, int) or grace_seats < 0:
        raise ValueError("grace_seats must be a non-negative integer")
    series = _parse_seat_series(monthly_active_seats)
    seat_price = _to_decimal(annual_seat_price, "annual_seat_price")
    mult = _to_decimal(overage_multiplier, "overage_multiplier")
    rebate_pct = _to_decimal(volume_rebate_pct, "volume_rebate_pct")
    if rebate_pct > Decimal("100"):
        raise ValueError("volume_rebate_pct must be <= 100")

    basis_seats, raw_overage = _effective_overage_seats(committed_seats, series, billing_method)
    billable_overage = max(Decimal("0"), raw_overage - Decimal(grace_seats))
    overage_unit_price = seat_price * mult
    gross_trueup = _q2(_tiered_overage_charge(billable_overage, overage_unit_price, overage_tiers))
    commit_total = _q2(Decimal(committed_seats) * seat_price)

    credit_memo = Decimal("0.00")
    if allow_credit_below_commit and basis_seats < Decimal(committed_seats):
        credit_memo = _q2((Decimal(committed_seats) - basis_seats) * seat_price)

    rebate_amount = _q2(gross_trueup * (rebate_pct / Decimal("100")))
    net_trueup = _q2(gross_trueup - rebate_amount - credit_memo)

    return {
        "plugin_id": PLUGIN_ID,
        "currency": currency.upper(),
        "billing_method": billing_method,
        "committed_seats": committed_seats,
        "months_observed": len(series),
        "peak_seats": max(series),
        "avg_seats": f"{(Decimal(sum(series)) / Decimal(len(series))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}",
        "ending_seats": series[-1],
        "basis_seats": f"{basis_seats.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}",
        "billable_overage_seats": f"{billable_overage.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}",
        "annual_commit_usd": f"{commit_total:.2f}",
        "gross_trueup_usd": f"{gross_trueup:.2f}",
        "volume_rebate_usd": f"{rebate_amount:.2f}",
        "credit_memo_usd": f"{credit_memo:.2f}",
        "net_trueup_due_usd": f"{net_trueup:.2f}",
        "total_contract_value_usd": f"{_q2(commit_total + net_trueup):.2f}",
    }


def compare_trueup_methods(
    committed_seats: int,
    monthly_active_seats: list[int],
    annual_seat_price: str | float | int,
    grace_seats: int = 0,
    currency: str = "USD",
) -> dict[str, Any]:
    """Compare true-up totals across high-water-mark, average, and ending seat bases."""
    results = [
        calculate_seat_trueup(
            committed_seats=committed_seats,
            monthly_active_seats=monthly_active_seats,
            annual_seat_price=annual_seat_price,
            billing_method=m,
            grace_seats=grace_seats,
            currency=currency,
        )
        for m in BILLING_METHODS
    ]
    amounts = [Decimal(r["net_trueup_due_usd"]) for r in results]
    return {
        "plugin_id": PLUGIN_ID,
        "currency": currency.upper(),
        "max_spread_usd": f"{_q2(max(amounts) - min(amounts)):.2f}",
        "methods": results,
    }


def calculate_renewal_commit(
    monthly_active_seats: list[int],
    annual_seat_price: str | float | int,
    growth_buffer_pct: str | float | int = "10.0",
    commit_discount_pct: str | float | int = "12.0",
) -> dict[str, Any]:
    """Recommend next-year committed seat count from usage trend and growth buffer."""
    series = _parse_seat_series(monthly_active_seats)
    seat_price = _to_decimal(annual_seat_price, "annual_seat_price")
    buf_pct = _to_decimal(growth_buffer_pct, "growth_buffer_pct")
    disc_pct = _to_decimal(commit_discount_pct, "commit_discount_pct")
    if disc_pct > Decimal("90"):
        raise ValueError("commit_discount_pct must be <= 90")

    peak = Decimal(max(series))
    ending = Decimal(series[-1])
    base = max(ending, (peak + ending) / Decimal("2"))
    recommended_float = base * (Decimal("1") + buf_pct / Decimal("100"))
    recommended_seats = int(recommended_float.to_integral_value(rounding="ROUND_CEILING"))
    list_cost = _q2(Decimal(recommended_seats) * seat_price)
    discounted_price = _q2(seat_price * (Decimal("1") - disc_pct / Decimal("100")))
    commit_cost = _q2(Decimal(recommended_seats) * discounted_price)
    return {
        "plugin_id": PLUGIN_ID,
        "recommended_commit_seats": recommended_seats,
        "list_unit_price": f"{_q2(seat_price):.2f}",
        "discounted_unit_price": f"{discounted_price:.2f}",
        "list_annual_cost": f"{list_cost:.2f}",
        "committed_annual_cost": f"{commit_cost:.2f}",
        "estimated_discount_savings": f"{_q2(list_cost - commit_cost):.2f}",
    }


def reconcile_account_trueups(accounts: list[dict[str, Any]], currency: str = "USD") -> dict[str, Any]:
    """Reconcile seat true-up charges across multiple enterprise accounts."""
    if not isinstance(accounts, list) or not accounts:
        raise ValueError("accounts must be a non-empty list")
    rows: list[dict[str, Any]] = []
    tot_commit = Decimal("0.00")
    tot_trueup = Decimal("0.00")
    tot_credit = Decimal("0.00")
    seen: set[str] = set()
    for idx, acc in enumerate(accounts):
        if not isinstance(acc, dict):
            raise ValueError(f"accounts[{idx}] must be an object")
        aid = str(acc.get("account_id", "")).strip()
        if not aid:
            raise ValueError(f"accounts[{idx}].account_id is required")
        if aid in seen:
            raise ValueError(f"Duplicate account_id: {aid}")
        seen.add(aid)
        res = calculate_seat_trueup(
            committed_seats=acc.get("committed_seats", 0),
            monthly_active_seats=acc.get("monthly_active_seats", []),
            annual_seat_price=acc.get("annual_seat_price", "0.00"),
            billing_method=acc.get("billing_method", "high_water_mark"),
            grace_seats=acc.get("grace_seats", 0),
            volume_rebate_pct=acc.get("volume_rebate_pct", "0.0"),
            allow_credit_below_commit=bool(acc.get("allow_credit_below_commit", False)),
            currency=currency,
        )
        tot_commit += Decimal(res["annual_commit_usd"])
        tot_trueup += Decimal(res["net_trueup_due_usd"])
        tot_credit += Decimal(res["credit_memo_usd"])
        rows.append(
            {
                "account_id": aid,
                "billing_method": res["billing_method"],
                "annual_commit_usd": res["annual_commit_usd"],
                "net_trueup_due_usd": res["net_trueup_due_usd"],
                "credit_memo_usd": res["credit_memo_usd"],
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "currency": currency.upper(),
        "account_count": len(rows),
        "total_commit_usd": f"{_q2(tot_commit):.2f}",
        "total_net_trueup_usd": f"{_q2(tot_trueup):.2f}",
        "total_credits_usd": f"{_q2(tot_credit):.2f}",
        "accounts": rows,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calculate_seat_trueup",
        "description": "Compute Decimal-exact enterprise seat true-up invoice, rebate, and credit memo.",
        "inputSchema": {
            "type": "object",
            "required": ["committed_seats", "monthly_active_seats", "annual_seat_price"],
            "properties": {
                "committed_seats": {"type": "integer", "minimum": 0},
                "monthly_active_seats": {"type": "array", "minItems": 1, "items": {"type": "integer"}},
                "annual_seat_price": {"type": ["string", "number"]},
                "billing_method": {"type": "string", "enum": list(BILLING_METHODS), "default": "high_water_mark"},
                "grace_seats": {"type": "integer", "default": 0},
                "volume_rebate_pct": {"type": ["string", "number"], "default": "0.0"},
            },
        },
    },
    {
        "name": "compare_trueup_methods",
        "description": "Compare true-up totals across high-water-mark, average, and ending seat bases.",
        "inputSchema": {
            "type": "object",
            "required": ["committed_seats", "monthly_active_seats", "annual_seat_price"],
            "properties": {
                "committed_seats": {"type": "integer", "minimum": 0},
                "monthly_active_seats": {"type": "array", "minItems": 1, "items": {"type": "integer"}},
                "annual_seat_price": {"type": ["string", "number"]},
                "grace_seats": {"type": "integer", "default": 0},
            },
        },
    },
    {
        "name": "calculate_renewal_commit",
        "description": "Recommend next-year committed seat count from usage trend and growth buffer.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_active_seats", "annual_seat_price"],
            "properties": {
                "monthly_active_seats": {"type": "array", "minItems": 1, "items": {"type": "integer"}},
                "annual_seat_price": {"type": ["string", "number"]},
                "growth_buffer_pct": {"type": ["string", "number"], "default": "10.0"},
                "commit_discount_pct": {"type": ["string", "number"], "default": "12.0"},
            },
        },
    },
    {
        "name": "reconcile_account_trueups",
        "description": "Aggregate seat true-up charges and credit memos across enterprise accounts.",
        "inputSchema": {
            "type": "object",
            "required": ["accounts"],
            "properties": {"accounts": {"type": "array", "minItems": 1}},
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the seat true-up calculator."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "calculate_seat_trueup":
        return calculate_seat_trueup(**args)
    if name == "compare_trueup_methods":
        return compare_trueup_methods(**args)
    if name == "calculate_renewal_commit":
        return calculate_renewal_commit(**args)
    if name == "reconcile_account_trueups":
        return reconcile_account_trueups(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Annual Enterprise Seat True-Up Calculator")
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
