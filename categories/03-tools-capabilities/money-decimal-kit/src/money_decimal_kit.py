"""Pure-stdlib exact Decimal financial arithmetic toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_HALF_UP, ROUND_UP
from typing import Any

PLUGIN_ID = "superai-money-decimal-kit"

_ROUND_MODES: dict[str, str] = {
    "HALF_UP": ROUND_HALF_UP,
    "HALF_EVEN": ROUND_HALF_EVEN,
    "DOWN": ROUND_DOWN,
    "UP": ROUND_UP,
    "FLOOR": ROUND_FLOOR,
    "CEILING": ROUND_CEILING,
}

_CURRENCY_DECIMALS: dict[str, int] = {
    "JPY": 0, "KRW": 0, "VND": 0, "CLP": 0,
    "KWD": 3, "BHD": 3, "OMR": 3, "TND": 3,
    "USD": 2, "EUR": 2, "CNY": 2, "GBP": 2, "CHF": 2, "CAD": 2, "AUD": 2, "SGD": 2, "HKD": 2,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "money_round_calc",
        "description": "Perform exact Decimal arithmetic (sum/subtract/multiply/divide/round) with currency rounding.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": ["sum", "subtract", "multiply", "divide", "round"]},
                "amounts": {"type": "array", "items": {"type": ["string", "number"]}},
                "currency": {"type": "string"},
                "rounding": {"type": "string", "enum": list(_ROUND_MODES.keys())},
                "decimals": {"type": "integer"},
            },
            "required": ["operation", "amounts"],
        },
    },
    {
        "name": "split_amount",
        "description": "Split an exact amount equally or by weights using the largest-remainder method.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total": {"type": ["string", "number"]},
                "currency": {"type": "string"},
                "shares": {"type": "integer"},
                "weights": {"type": "array", "items": {"type": ["string", "number"]}},
            },
            "required": ["total"],
        },
    },
    {
        "name": "convert_currency",
        "description": "Convert a monetary amount using an offline rate map relative to a base currency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "amount": {"type": ["string", "number"]},
                "from_currency": {"type": "string"},
                "to_currencies": {"type": "array", "items": {"type": "string"}},
                "rates": {"type": "object"},
                "base_currency": {"type": "string"},
                "rounding": {"type": "string", "enum": list(_ROUND_MODES.keys())},
            },
            "required": ["amount", "from_currency", "to_currencies", "rates"],
        },
    },
    {
        "name": "calc_tax_vat",
        "description": "Compute net, tax, and gross amounts for tax-exclusive or tax-inclusive pricing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "amount": {"type": ["string", "number"]},
                "tax_rate": {"type": ["string", "number"]},
                "inclusive": {"type": "boolean"},
                "currency": {"type": "string"},
                "rounding": {"type": "string", "enum": list(_ROUND_MODES.keys())},
            },
            "required": ["amount", "tax_rate"],
        },
    },
    {
        "name": "amortize_loan",
        "description": "Generate an exact loan amortization schedule (equal_payment or equal_principal).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "principal": {"type": ["string", "number"]},
                "annual_rate": {"type": ["string", "number"]},
                "months": {"type": "integer"},
                "method": {"type": "string", "enum": ["equal_payment", "equal_principal"]},
                "currency": {"type": "string"},
            },
            "required": ["principal", "annual_rate", "months"],
        },
    },
]


def _to_dec(val: Any, name: str = "value") -> Decimal:
    if isinstance(val, bool):
        raise ValueError(f"{name} cannot be boolean")
    try:
        d = Decimal(str(val).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal for {name}: {val!r}") from exc
    if not d.is_finite():
        raise ValueError(f"Non-finite decimal for {name}: {val!r}")
    return d


def _minor_units(currency: str, override: int | None = None) -> int:
    if override is not None:
        if override < 0 or override > 8:
            raise ValueError("decimals must be between 0 and 8")
        return override
    return _CURRENCY_DECIMALS.get(currency.upper(), 2)


def _quant(value: Decimal, decimals: int, rounding: str = "HALF_EVEN") -> Decimal:
    rmode = _ROUND_MODES.get(rounding)
    if rmode is None:
        raise ValueError(f"Unsupported rounding mode: {rounding!r}")
    q = Decimal(1) if decimals == 0 else Decimal(10) ** (-decimals)
    return value.quantize(q, rounding=rmode)


def money_round_calc(
    operation: str,
    amounts: list[Any],
    currency: str = "USD",
    rounding: str = "HALF_EVEN",
    decimals: int | None = None,
) -> dict[str, Any]:
    """Perform exact Decimal monetary arithmetic."""
    if not isinstance(amounts, list) or not amounts:
        raise ValueError("amounts must be a non-empty list")
    decs = [_to_dec(a, f"amounts[{i}]") for i, a in enumerate(amounts)]
    prec = _minor_units(currency, decimals)

    if operation == "round":
        raw = decs[0]
    elif operation == "sum":
        raw = sum(decs, Decimal(0))
    elif operation == "subtract":
        raw = decs[0] - sum(decs[1:], Decimal(0))
    elif operation == "multiply":
        raw = decs[0]
        for d in decs[1:]:
            raw *= d
    elif operation == "divide":
        raw = decs[0]
        for d in decs[1:]:
            if d == 0:
                raise ValueError("Division by zero")
            raw /= d
    else:
        raise ValueError(f"Unsupported operation: {operation!r}")

    rounded = _quant(raw, prec, rounding)
    return {
        "operation": operation,
        "currency": currency.upper(),
        "decimals": prec,
        "rounding": rounding,
        "exact_raw": format(raw.normalize(), "f") if raw != 0 else "0",
        "result": f"{rounded:.{prec}f}",
    }


def split_amount(
    total: Any,
    currency: str = "USD",
    shares: int | None = None,
    weights: list[Any] | None = None,
) -> dict[str, Any]:
    """Split an exact amount using largest-remainder allocation to preserve exact sum."""
    prec = _minor_units(currency)
    scale = Decimal(10) ** prec
    total_dec = _quant(_to_dec(total, "total"), prec, "HALF_UP")
    total_units = int(total_dec * scale)

    if weights is not None:
        if not isinstance(weights, list) or not weights:
            raise ValueError("weights must be a non-empty list")
        w_decs = [_to_dec(w, f"weights[{i}]") for i, w in enumerate(weights)]
        if any(w < 0 for w in w_decs) or sum(w_decs, Decimal(0)) <= 0:
            raise ValueError("weights must be non-negative with positive sum")
    elif shares is not None:
        if int(shares) < 1:
            raise ValueError("shares must be >= 1")
        w_decs = [Decimal(1)] * int(shares)
    else:
        raise ValueError("Provide either 'shares' or 'weights'")

    w_sum = sum(w_decs, Decimal(0))
    sign = -1 if total_units < 0 else 1
    abs_units = abs(total_units)

    floors: list[int] = []
    remainders: list[tuple[Decimal, int]] = []
    for idx, w in enumerate(w_decs):
        exact = (Decimal(abs_units) * w) / w_sum
        fl = int(exact.to_integral_value(rounding=ROUND_FLOOR))
        floors.append(fl)
        remainders.append((exact - Decimal(fl), idx))

    leftover = abs_units - sum(floors)
    remainders.sort(key=lambda pair: (-pair[0], pair[1]))
    for i in range(leftover):
        floors[remainders[i][1]] += 1

    alloc_decs = [Decimal(sign * u) / scale for u in floors]
    return {
        "currency": currency.upper(),
        "total": f"{total_dec:.{prec}f}",
        "count": len(alloc_decs),
        "allocations": [f"{a:.{prec}f}" for a in alloc_decs],
        "sum_check": f"{sum(alloc_decs, Decimal(0)):.{prec}f}",
    }


def convert_currency(
    amount: Any,
    from_currency: str,
    to_currencies: list[str],
    rates: dict[str, Any],
    base_currency: str = "USD",
    rounding: str = "HALF_EVEN",
) -> dict[str, Any]:
    """Convert monetary amount using an offline rate map relative to base_currency."""
    if not isinstance(rates, dict) or not rates:
        raise ValueError("rates must be a non-empty object")
    if not isinstance(to_currencies, list) or not to_currencies:
        raise ValueError("to_currencies must be a non-empty list")
    base = base_currency.upper()
    rate_map = {k.upper(): _to_dec(v, f"rates[{k}]") for k, v in rates.items()}
    rate_map.setdefault(base, Decimal(1))

    src = from_currency.upper()
    if src not in rate_map or rate_map[src] <= 0:
        raise ValueError(f"Missing or invalid FX rate for {src}")
    amt = _to_dec(amount, "amount")
    amt_base = amt / rate_map[src]

    results: dict[str, Any] = {}
    for code in to_currencies:
        tgt = str(code).upper()
        if tgt not in rate_map or rate_map[tgt] <= 0:
            raise ValueError(f"Missing or invalid FX rate for {tgt}")
        prec = _minor_units(tgt)
        conv = _quant(amt_base * rate_map[tgt], prec, rounding)
        eff_rate = rate_map[tgt] / rate_map[src]
        results[tgt] = {
            "amount": f"{conv:.{prec}f}",
            "rate": f"{_quant(eff_rate, 6, 'HALF_UP'):.6f}",
            "decimals": prec,
        }
    return {"source_currency": src, "source_amount": str(amt), "base_currency": base, "conversions": results}


def calc_tax_vat(
    amount: Any,
    tax_rate: Any,
    inclusive: bool = False,
    currency: str = "USD",
    rounding: str = "HALF_UP",
) -> dict[str, Any]:
    """Calculate net, tax, and gross monetary amounts."""
    prec = _minor_units(currency)
    amt = _to_dec(amount, "amount")
    rate = _to_dec(tax_rate, "tax_rate")
    if rate < 0 or rate > 1:
        raise ValueError("tax_rate must be a decimal ratio between 0 and 1 (e.g., 0.13)")

    if inclusive:
        gross = _quant(amt, prec, rounding)
        net = _quant(gross / (Decimal(1) + rate), prec, rounding)
        tax = gross - net
    else:
        net = _quant(amt, prec, rounding)
        tax = _quant(net * rate, prec, rounding)
        gross = net + tax

    return {
        "currency": currency.upper(),
        "inclusive": inclusive,
        "tax_rate": str(rate),
        "net": f"{net:.{prec}f}",
        "tax": f"{tax:.{prec}f}",
        "gross": f"{gross:.{prec}f}",
    }


def amortize_loan(
    principal: Any,
    annual_rate: Any,
    months: int,
    method: str = "equal_payment",
    currency: str = "USD",
) -> dict[str, Any]:
    """Generate an exact loan amortization schedule."""
    if method not in ("equal_payment", "equal_principal"):
        raise ValueError("method must be 'equal_payment' or 'equal_principal'")
    if months < 1 or months > 600:
        raise ValueError("months must be between 1 and 600")
    prec = _minor_units(currency)
    p = _quant(_to_dec(principal, "principal"), prec, "HALF_UP")
    ar = _to_dec(annual_rate, "annual_rate")
    if p <= 0 or ar < 0:
        raise ValueError("principal must be > 0 and annual_rate >= 0")

    r = ar / Decimal(12)
    schedule: list[dict[str, Any]] = []
    balance = p
    total_interest = Decimal(0)
    total_paid = Decimal(0)

    fixed_payment = Decimal(0)
    if method == "equal_payment":
        if r == 0:
            fixed_payment = _quant(p / Decimal(months), prec, "HALF_UP")
        else:
            factor = (Decimal(1) + r) ** months
            fixed_payment = _quant(p * (r * factor) / (factor - Decimal(1)), prec, "HALF_UP")

    base_principal = _quant(p / Decimal(months), prec, "HALF_UP")
    for m in range(1, months + 1):
        interest = _quant(balance * r, prec, "HALF_UP")
        if m == months:
            prin_part = balance
            payment = prin_part + interest
        elif method == "equal_payment":
            payment = fixed_payment
            prin_part = payment - interest
        else:
            prin_part = base_principal
            payment = prin_part + interest
        balance = balance - prin_part
        total_interest += interest
        total_paid += payment
        schedule.append({
            "month": m,
            "payment": f"{payment:.{prec}f}",
            "principal": f"{prin_part:.{prec}f}",
            "interest": f"{interest:.{prec}f}",
            "remaining_balance": f"{balance:.{prec}f}",
        })

    return {
        "currency": currency.upper(),
        "method": method,
        "principal": f"{p:.{prec}f}",
        "annual_rate": str(ar),
        "months": months,
        "total_paid": f"{total_paid:.{prec}f}",
        "total_interest": f"{total_interest:.{prec}f}",
        "schedule": schedule,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "money_round_calc":
            res = money_round_calc(
                operation=str(args["operation"]),
                amounts=args["amounts"],
                currency=str(args.get("currency", "USD")),
                rounding=str(args.get("rounding", "HALF_EVEN")),
                decimals=int(args["decimals"]) if args.get("decimals") is not None else None,
            )
        elif tool_name == "split_amount":
            res = split_amount(
                total=args["total"],
                currency=str(args.get("currency", "USD")),
                shares=args.get("shares"),
                weights=args.get("weights"),
            )
        elif tool_name == "convert_currency":
            res = convert_currency(
                amount=args["amount"],
                from_currency=str(args["from_currency"]),
                to_currencies=args["to_currencies"],
                rates=args["rates"],
                base_currency=str(args.get("base_currency", "USD")),
                rounding=str(args.get("rounding", "HALF_EVEN")),
            )
        elif tool_name == "calc_tax_vat":
            res = calc_tax_vat(
                amount=args["amount"],
                tax_rate=args["tax_rate"],
                inclusive=bool(args.get("inclusive", False)),
                currency=str(args.get("currency", "USD")),
                rounding=str(args.get("rounding", "HALF_UP")),
            )
        elif tool_name == "amortize_loan":
            res = amortize_loan(
                principal=args["principal"],
                annual_rate=args["annual_rate"],
                months=int(args["months"]),
                method=str(args.get("method", "equal_payment")),
                currency=str(args.get("currency", "USD")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Exact Decimal money calculator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
