"""Annual SaaS Deferred Revenue Schedule Gen (superai-rev-rec-schedule).

Pure Python 3.12 stdlib MCP plugin generating penny-exact ASC-606-style
straight-line monthly revenue recognition and deferred-revenue schedules across
contracts, mid-month starts, upgrades, and cancellations.
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import decimal
import json
import sys
from typing import Any

PLUGIN_ID = "superai-rev-rec-schedule"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_contract_schedule",
        "description": (
            "Generate a straight-line monthly revenue recognition and deferred "
            "revenue schedule for a single annual/multi-month SaaS contract."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "contract_id": {"type": "string"},
                "total_value_usd": {"type": "number", "minimum": 0},
                "start_date": {"type": "string"},
                "term_months": {"type": "integer", "minimum": 1, "maximum": 60, "default": 12},
                "method": {"type": "string", "enum": ["daily_exact", "equal_month"], "default": "daily_exact"},
            },
            "required": ["contract_id", "total_value_usd", "start_date"],
        },
    },
    {
        "name": "consolidate_portfolio_schedule",
        "description": (
            "Roll up multiple SaaS contracts (including optional cancellations) "
            "into a consolidated monthly recognized and deferred revenue schedule."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "contracts": {"type": "array", "items": {"type": "object"}},
                "method": {"type": "string", "enum": ["daily_exact", "equal_month"], "default": "daily_exact"},
            },
            "required": ["contracts"],
        },
    },
    {
        "name": "apply_contract_cancellation",
        "description": (
            "Compute earned revenue through cancellation date, remaining unearned "
            "credit/refund, and shortened schedule."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "contract_id": {"type": "string"},
                "total_value_usd": {"type": "number", "minimum": 0},
                "start_date": {"type": "string"},
                "cancel_date": {"type": "string"},
                "term_months": {"type": "integer", "minimum": 1, "maximum": 60, "default": 12},
            },
            "required": ["contract_id", "total_value_usd", "start_date", "cancel_date"],
        },
    },
    {
        "name": "verify_schedule_reconciliation",
        "description": (
            "Verify that recognized revenue sum plus ending deferred balance "
            "equals total invoiced contract value."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "schedule": {"type": "object"},
                "tolerance_usd": {"type": "number", "minimum": 0, "default": 0.01},
            },
            "required": ["schedule"],
        },
    },
]


def _dec(val: Any, name: str) -> decimal.Decimal:
    try:
        out = decimal.Decimal(str(val))
    except (decimal.InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be a valid decimal.") from exc
    if not out.is_finite() or out < 0:
        raise ValueError(f"Field '{name}' must be finite and >= 0.")
    return out


def _cents(val: decimal.Decimal) -> decimal.Decimal:
    return val.quantize(decimal.Decimal("0.01"), rounding=decimal.ROUND_HALF_UP)


def _parse_date(raw: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(raw).strip()[:10])
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date: {raw!r}") from exc


def _add_months(start: dt.date, months: int) -> dt.date:
    total = (start.month - 1) + months
    year = start.year + total // 12
    month = (total % 12) + 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(start.day, last_day)
    return dt.date(year, month, day)


def build_contract_schedule(
    contract_id: str,
    total_value_usd: float,
    start_date: str,
    term_months: int = 12,
    method: str = "daily_exact",
) -> dict[str, Any]:
    """Build a monthly revenue recognition and deferred-revenue schedule."""
    if method not in {"daily_exact", "equal_month"}:
        raise ValueError(f"Unsupported recognition method: {method!r}.")
    if term_months < 1 or term_months > 60:
        raise ValueError("'term_months' must be between 1 and 60.")
    total_val = _cents(_dec(total_value_usd, "total_value_usd"))
    start = _parse_date(start_date)
    end_exclusive = _add_months(start, int(term_months))
    end_inclusive = end_exclusive - dt.timedelta(days=1)

    rows: list[dict[str, Any]] = []
    if method == "equal_month":
        running = decimal.Decimal("0.00")
        deferred = total_val
        for i in range(int(term_months)):
            m_date = _add_months(dt.date(start.year, start.month, 1), i)
            period = f"{m_date.year:04d}-{m_date.month:02d}"
            if i == int(term_months) - 1:
                rec = total_val - running
            else:
                rec = _cents(total_val / decimal.Decimal(str(term_months)))
                running += rec
            deferred = total_val - sum((decimal.Decimal(str(r["recognized_usd"])) for r in rows), decimal.Decimal("0.00")) - rec
            rows.append({"period": period, "days_active": None, "recognized_usd": float(rec), "ending_deferred_usd": float(deferred)})
    else:
        total_days = (end_exclusive - start).days
        bucket_days: list[tuple[str, int]] = []
        cursor = start
        while cursor < end_exclusive:
            m_last = calendar.monthrange(cursor.year, cursor.month)[1]
            m_end_exc = dt.date(cursor.year, cursor.month, m_last) + dt.timedelta(days=1)
            seg_end = min(end_exclusive, m_end_exc)
            days = (seg_end - cursor).days
            bucket_days.append((f"{cursor.year:04d}-{cursor.month:02d}", days))
            cursor = seg_end

        running = decimal.Decimal("0.00")
        deferred = total_val
        for idx, (period, days) in enumerate(bucket_days):
            if idx == len(bucket_days) - 1:
                rec = total_val - running
            else:
                rec = _cents(total_val * decimal.Decimal(days) / decimal.Decimal(total_days))
                running += rec
            deferred -= rec
            rows.append({"period": period, "days_active": days, "recognized_usd": float(rec), "ending_deferred_usd": float(deferred)})

    return {
        "plugin_id": PLUGIN_ID,
        "contract_id": str(contract_id),
        "method": method,
        "start_date": start.isoformat(),
        "end_date": end_inclusive.isoformat(),
        "total_value_usd": float(total_val),
        "recognized_total_usd": float(sum((decimal.Decimal(str(r["recognized_usd"])) for r in rows), decimal.Decimal("0.00"))),
        "ending_deferred_usd": rows[-1]["ending_deferred_usd"] if rows else float(total_val),
        "schedule": rows,
    }


def apply_contract_cancellation(
    contract_id: str,
    total_value_usd: float,
    start_date: str,
    cancel_date: str,
    term_months: int = 12,
) -> dict[str, Any]:
    """Compute earned revenue and unearned refund on early cancellation."""
    total_val = _cents(_dec(total_value_usd, "total_value_usd"))
    start = _parse_date(start_date)
    cancel = _parse_date(cancel_date)
    end_exclusive = _add_months(start, int(term_months))
    total_days = (end_exclusive - start).days

    if cancel <= start:
        earned_days = 0
    elif cancel >= end_exclusive:
        earned_days = total_days
    else:
        earned_days = (cancel - start).days

    earned = _cents(total_val * decimal.Decimal(earned_days) / decimal.Decimal(total_days))
    unearned = total_val - earned
    return {
        "plugin_id": PLUGIN_ID,
        "contract_id": str(contract_id),
        "start_date": start.isoformat(),
        "cancel_date": cancel.isoformat(),
        "total_days": total_days,
        "earned_days": earned_days,
        "total_value_usd": float(total_val),
        "earned_revenue_usd": float(earned),
        "unearned_credit_usd": float(unearned),
    }


def consolidate_portfolio_schedule(
    contracts: list[dict[str, Any]],
    method: str = "daily_exact",
) -> dict[str, Any]:
    """Roll up multiple contracts into a consolidated monthly revenue schedule."""
    if not isinstance(contracts, list) or not contracts:
        raise ValueError("'contracts' must be a non-empty list.")

    rec_by_period: dict[str, decimal.Decimal] = {}
    def_by_period: dict[str, decimal.Decimal] = {}
    total_contract_value = decimal.Decimal("0.00")

    for idx, c in enumerate(contracts):
        if not isinstance(c, dict):
            raise ValueError(f"contracts[{idx}] must be an object.")
        cid = str(c.get("contract_id", f"C-{idx + 1}"))
        val = float(_dec(c.get("total_value_usd", 0), f"{cid}.total_value_usd"))
        start = str(c["start_date"])
        term = int(c.get("term_months", 12))
        sched = build_contract_schedule(cid, val, start, term_months=term, method=method)
        total_contract_value += _cents(_dec(val, "total_value_usd"))
        for row in sched["schedule"]:
            p = row["period"]
            rec_by_period[p] = rec_by_period.get(p, decimal.Decimal("0.00")) + decimal.Decimal(str(row["recognized_usd"]))
            def_by_period[p] = def_by_period.get(p, decimal.Decimal("0.00")) + decimal.Decimal(str(row["ending_deferred_usd"]))

    rows = [
        {
            "period": p,
            "recognized_usd": float(_cents(rec_by_period[p])),
            "ending_deferred_usd": float(_cents(def_by_period.get(p, decimal.Decimal("0.00")))),
        }
        for p in sorted(rec_by_period.keys())
    ]
    rec_sum = sum((decimal.Decimal(str(r["recognized_usd"])) for r in rows), decimal.Decimal("0.00"))
    return {
        "plugin_id": PLUGIN_ID,
        "contract_count": len(contracts),
        "total_value_usd": float(total_contract_value),
        "recognized_total_usd": float(_cents(rec_sum)),
        "ending_deferred_usd": rows[-1]["ending_deferred_usd"] if rows else 0.0,
        "schedule": rows,
    }


def verify_schedule_reconciliation(
    schedule: dict[str, Any],
    tolerance_usd: float = 0.01,
) -> dict[str, Any]:
    """Check accounting identity: recognized_total + ending_deferred == total_value."""
    if not isinstance(schedule, dict) or "schedule" not in schedule:
        raise ValueError("'schedule' must be a schedule object.")
    tol = _dec(tolerance_usd, "tolerance_usd")
    total_val = _dec(schedule.get("total_value_usd", 0), "total_value_usd")
    rec_sum = sum((decimal.Decimal(str(r["recognized_usd"])) for r in schedule["schedule"]), decimal.Decimal("0.00"))
    end_def = _dec(schedule.get("ending_deferred_usd", 0), "ending_deferred_usd")
    variance = (rec_sum + end_def) - total_val
    return {
        "plugin_id": PLUGIN_ID,
        "total_value_usd": float(_cents(total_val)),
        "recognized_sum_usd": float(_cents(rec_sum)),
        "ending_deferred_usd": float(_cents(end_def)),
        "variance_usd": float(_cents(variance)),
        "reconciled": abs(variance) <= tol,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "build_contract_schedule":
        return build_contract_schedule(
            contract_id=str(args.get("contract_id", "C-1")),
            total_value_usd=args.get("total_value_usd", 0),
            start_date=str(args.get("start_date", "")),
            term_months=int(args.get("term_months", 12)),
            method=str(args.get("method", "daily_exact")),
        )
    if name == "consolidate_portfolio_schedule":
        return consolidate_portfolio_schedule(
            contracts=args.get("contracts", []),
            method=str(args.get("method", "daily_exact")),
        )
    if name == "apply_contract_cancellation":
        return apply_contract_cancellation(
            contract_id=str(args.get("contract_id", "C-1")),
            total_value_usd=args.get("total_value_usd", 0),
            start_date=str(args.get("start_date", "")),
            cancel_date=str(args.get("cancel_date", "")),
            term_months=int(args.get("term_months", 12)),
        )
    if name == "verify_schedule_reconciliation":
        return verify_schedule_reconciliation(
            schedule=args.get("schedule", {}),
            tolerance_usd=float(args.get("tolerance_usd", 0.01)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Annual SaaS Deferred Revenue Schedule Gen CLI")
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
