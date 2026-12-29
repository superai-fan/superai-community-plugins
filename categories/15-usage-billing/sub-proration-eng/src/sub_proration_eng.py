"""Mid-Cycle Upgrade/Downgrade Proration Engine (pure Python 3.12 stdlib, Decimal-exact)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

PLUGIN_ID = "superai-sub-proration-eng"

CENT = Decimal("0.01")


def _to_decimal(value: Any, field: str, allow_negative: bool = False) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} must be a valid decimal value")
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field} must be a valid decimal value") from exc
    if not dec.is_finite():
        raise ValueError(f"{field} must be finite")
    if not allow_negative and dec < Decimal("0"):
        raise ValueError(f"{field} must be >= 0")
    return dec


def _q2(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _parse_iso_utc(raw: Any, field: str) -> datetime:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"{field} must be an ISO-8601 timestamp string")
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{field} is not a valid ISO-8601 timestamp") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _period_seconds(period_start: Any, period_end: Any, change_at: Any) -> tuple[datetime, datetime, datetime, int, int]:
    start = _parse_iso_utc(period_start, "period_start")
    end = _parse_iso_utc(period_end, "period_end")
    change = _parse_iso_utc(change_at, "change_at")
    if end <= start:
        raise ValueError("period_end must be after period_start")
    if change < start or change > end:
        raise ValueError("change_at must be within [period_start, period_end]")
    total_sec = int((end - start).total_seconds())
    rem_sec = int((end - change).total_seconds())
    return start, end, change, total_sec, rem_sec


def calculate_plan_proration(
    period_start: str,
    period_end: str,
    change_at: str,
    old_plan_price: str | float | int,
    new_plan_price: str | float | int,
    old_plan_name: str = "Old Plan",
    new_plan_name: str = "New Plan",
    currency: str = "USD",
) -> dict[str, Any]:
    """Compute exact second-level unused credit, new charge, and invoice lines."""
    start, end, change, total_sec, rem_sec = _period_seconds(period_start, period_end, change_at)
    old_price = _to_decimal(old_plan_price, "old_plan_price")
    new_price = _to_decimal(new_plan_price, "new_plan_price")

    total_d = Decimal(total_sec)
    rem_d = Decimal(rem_sec)
    used_sec = total_sec - rem_sec
    rem_ratio = rem_d / total_d

    unused_credit = _q2(-(old_price * rem_ratio))
    new_charge = _q2(new_price * rem_ratio)
    net_due = _q2(new_charge + unused_credit)

    if new_price > old_price:
        change_type = "upgrade"
    elif new_price < old_price:
        change_type = "downgrade"
    else:
        change_type = "lateral"

    lines = [
        {
            "description": f"Unused time on {old_plan_name}",
            "kind": "credit",
            "seconds": rem_sec,
            "amount": f"{unused_credit:.2f}",
        },
        {
            "description": f"Remaining time on {new_plan_name}",
            "kind": "charge",
            "seconds": rem_sec,
            "amount": f"{new_charge:.2f}",
        },
    ]

    return {
        "plugin_id": PLUGIN_ID,
        "currency": currency.upper(),
        "change_type": change_type,
        "period_start": start.isoformat().replace("+00:00", "Z"),
        "period_end": end.isoformat().replace("+00:00", "Z"),
        "change_at": change.isoformat().replace("+00:00", "Z"),
        "total_seconds": total_sec,
        "used_seconds": used_sec,
        "remaining_seconds": rem_sec,
        "remaining_fraction": f"{rem_ratio.quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP):.6f}",
        "unused_credit": f"{unused_credit:.2f}",
        "prorated_new_charge": f"{new_charge:.2f}",
        "net_amount_due": f"{net_due:.2f}",
        "amount_due_now": f"{max(Decimal('0.00'), net_due):.2f}",
        "credit_memo_balance": f"{abs(min(Decimal('0.00'), net_due)):.2f}",
        "invoice_lines": lines,
    }


def calculate_seat_proration(
    period_start: str,
    period_end: str,
    change_at: str,
    old_seats: int,
    new_seats: int,
    price_per_seat: str | float | int,
    currency: str = "USD",
) -> dict[str, Any]:
    """Prorate mid-cycle seat additions or removals with Decimal precision."""
    if isinstance(old_seats, bool) or not isinstance(old_seats, int) or old_seats < 0:
        raise ValueError("old_seats must be a non-negative integer")
    if isinstance(new_seats, bool) or not isinstance(new_seats, int) or new_seats < 0:
        raise ValueError("new_seats must be a non-negative integer")
    seat_price = _to_decimal(price_per_seat, "price_per_seat")
    res = calculate_plan_proration(
        period_start=period_start,
        period_end=period_end,
        change_at=change_at,
        old_plan_price=str(seat_price * Decimal(old_seats)),
        new_plan_price=str(seat_price * Decimal(new_seats)),
        old_plan_name=f"{old_seats} seats",
        new_plan_name=f"{new_seats} seats",
        currency=currency,
    )
    res["seat_delta"] = new_seats - old_seats
    res["price_per_seat"] = f"{_q2(seat_price):.2f}"
    return res


def simulate_multi_change_cycle(
    period_start: str,
    period_end: str,
    initial_price: str | float | int,
    changes: list[dict[str, Any]],
    currency: str = "USD",
) -> dict[str, Any]:
    """Replay multiple mid-cycle price changes and reconcile exact total cycle invoice."""
    start = _parse_iso_utc(period_start, "period_start")
    end = _parse_iso_utc(period_end, "period_end")
    if end <= start:
        raise ValueError("period_end must be after period_start")
    if not isinstance(changes, list) or not changes:
        raise ValueError("changes must be a non-empty list")

    parsed_changes: list[tuple[datetime, Decimal, str]] = []
    for idx, ch in enumerate(changes):
        if not isinstance(ch, dict):
            raise ValueError(f"changes[{idx}] must be an object")
        dt = _parse_iso_utc(ch.get("change_at"), f"changes[{idx}].change_at")
        if dt < start or dt > end:
            raise ValueError(f"changes[{idx}].change_at must be within billing period")
        price = _to_decimal(ch.get("new_price"), f"changes[{idx}].new_price")
        label = str(ch.get("label", f"Change {idx + 1}")).strip() or f"Change {idx + 1}"
        parsed_changes.append((dt, price, label))
    parsed_changes.sort(key=lambda item: item[0])

    total_sec = Decimal(int((end - start).total_seconds()))
    current_price = _to_decimal(initial_price, "initial_price")
    cursor = start
    segments: list[dict[str, Any]] = []
    reconciled_total = Decimal("0.00")

    for dt, new_price, label in parsed_changes:
        seg_sec = int((dt - cursor).total_seconds())
        seg_charge = _q2(current_price * (Decimal(seg_sec) / total_sec))
        reconciled_total += seg_charge
        segments.append(
            {
                "from": cursor.isoformat().replace("+00:00", "Z"),
                "to": dt.isoformat().replace("+00:00", "Z"),
                "seconds": seg_sec,
                "active_plan_price": f"{_q2(current_price):.2f}",
                "prorated_charge": f"{seg_charge:.2f}",
                "next_event": label,
            }
        )
        cursor = dt
        current_price = new_price

    final_sec = int((end - cursor).total_seconds())
    final_charge = _q2(current_price * (Decimal(final_sec) / total_sec))
    reconciled_total += final_charge
    segments.append(
        {
            "from": cursor.isoformat().replace("+00:00", "Z"),
            "to": end.isoformat().replace("+00:00", "Z"),
            "seconds": final_sec,
            "active_plan_price": f"{_q2(current_price):.2f}",
            "prorated_charge": f"{final_charge:.2f}",
            "next_event": "period_end",
        }
    )

    return {
        "plugin_id": PLUGIN_ID,
        "currency": currency.upper(),
        "change_count": len(parsed_changes),
        "segment_count": len(segments),
        "total_cycle_charge": f"{_q2(reconciled_total):.2f}",
        "segments": segments,
    }


def preview_proration_schedule(
    period_start: str,
    period_end: str,
    old_plan_price: str | float | int,
    new_plan_price: str | float | int,
    step_days: int = 5,
    currency: str = "USD",
) -> dict[str, Any]:
    """Preview net due or credit across upcoming switch dates in a billing cycle."""
    if isinstance(step_days, bool) or not isinstance(step_days, int) or step_days <= 0:
        raise ValueError("step_days must be a positive integer")
    start = _parse_iso_utc(period_start, "period_start")
    end = _parse_iso_utc(period_end, "period_end")
    if end <= start:
        raise ValueError("period_end must be after period_start")

    rows: list[dict[str, Any]] = []
    cursor = start
    while cursor < end:
        item = calculate_plan_proration(
            period_start=period_start,
            period_end=period_end,
            change_at=cursor.isoformat().replace("+00:00", "Z"),
            old_plan_price=old_plan_price,
            new_plan_price=new_plan_price,
            currency=currency,
        )
        rows.append(
            {
                "switch_date": item["change_at"],
                "remaining_fraction": item["remaining_fraction"],
                "unused_credit": item["unused_credit"],
                "prorated_new_charge": item["prorated_new_charge"],
                "net_amount_due": item["net_amount_due"],
            }
        )
        cursor += timedelta(days=step_days)

    return {
        "plugin_id": PLUGIN_ID,
        "currency": currency.upper(),
        "step_days": step_days,
        "preview_count": len(rows),
        "schedule": rows,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calculate_plan_proration",
        "description": "Compute Decimal-exact second-level credit and charge for a mid-cycle plan switch.",
        "inputSchema": {
            "type": "object",
            "required": ["period_start", "period_end", "change_at", "old_plan_price", "new_plan_price"],
            "properties": {
                "period_start": {"type": "string"},
                "period_end": {"type": "string"},
                "change_at": {"type": "string"},
                "old_plan_price": {"type": ["string", "number"]},
                "new_plan_price": {"type": ["string", "number"]},
                "old_plan_name": {"type": "string"},
                "new_plan_name": {"type": "string"},
                "currency": {"type": "string", "default": "USD"},
            },
        },
    },
    {
        "name": "calculate_seat_proration",
        "description": "Compute Decimal-exact proration for mid-cycle seat additions or removals.",
        "inputSchema": {
            "type": "object",
            "required": ["period_start", "period_end", "change_at", "old_seats", "new_seats", "price_per_seat"],
            "properties": {
                "period_start": {"type": "string"},
                "period_end": {"type": "string"},
                "change_at": {"type": "string"},
                "old_seats": {"type": "integer", "minimum": 0},
                "new_seats": {"type": "integer", "minimum": 0},
                "price_per_seat": {"type": ["string", "number"]},
                "currency": {"type": "string", "default": "USD"},
            },
        },
    },
    {
        "name": "simulate_multi_change_cycle",
        "description": "Replay multiple mid-cycle plan changes and reconcile exact total cycle charge.",
        "inputSchema": {
            "type": "object",
            "required": ["period_start", "period_end", "initial_price", "changes"],
            "properties": {
                "period_start": {"type": "string"},
                "period_end": {"type": "string"},
                "initial_price": {"type": ["string", "number"]},
                "changes": {"type": "array", "minItems": 1},
                "currency": {"type": "string", "default": "USD"},
            },
        },
    },
    {
        "name": "preview_proration_schedule",
        "description": "Preview net due or credit across upcoming switch dates in a billing period.",
        "inputSchema": {
            "type": "object",
            "required": ["period_start", "period_end", "old_plan_price", "new_plan_price"],
            "properties": {
                "period_start": {"type": "string"},
                "period_end": {"type": "string"},
                "old_plan_price": {"type": ["string", "number"]},
                "new_plan_price": {"type": ["string", "number"]},
                "step_days": {"type": "integer", "default": 5},
                "currency": {"type": "string", "default": "USD"},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the subscription proration engine."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "calculate_plan_proration":
        return calculate_plan_proration(**args)
    if name == "calculate_seat_proration":
        return calculate_seat_proration(**args)
    if name == "simulate_multi_change_cycle":
        return simulate_multi_change_cycle(**args)
    if name == "preview_proration_schedule":
        return preview_proration_schedule(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Mid-Cycle Upgrade/Downgrade Proration")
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
