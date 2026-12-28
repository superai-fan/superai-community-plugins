"""Multi-Region VAT/GST Invoice Tax Calculator (superai-invoice-tax-calc).

Pure Python 3.12 stdlib MCP plugin computing inclusive and exclusive VAT/GST
taxes with exact Decimal half_up or half_even rounding, multi-currency FX
conversion, and B2B reverse-charge breakdowns.
"""

from __future__ import annotations

import argparse
import decimal
import json
import sys
from typing import Any

PLUGIN_ID = "superai-invoice-tax-calc"

# Indicative standard digital-services VAT/GST rates (caller may override).
REGIONAL_TAX_RATES: dict[str, dict[str, Any]] = {
    "DE": {"label": "Germany VAT", "rate_pct": "19.0", "supports_reverse_charge": True},
    "FR": {"label": "France VAT", "rate_pct": "20.0", "supports_reverse_charge": True},
    "NL": {"label": "Netherlands VAT", "rate_pct": "21.0", "supports_reverse_charge": True},
    "GB": {"label": "United Kingdom VAT", "rate_pct": "20.0", "supports_reverse_charge": True},
    "SG": {"label": "Singapore GST", "rate_pct": "9.0", "supports_reverse_charge": True},
    "JP": {"label": "Japan Consumption Tax", "rate_pct": "10.0", "supports_reverse_charge": False},
    "AU": {"label": "Australia GST", "rate_pct": "10.0", "supports_reverse_charge": True},
    "CN": {"label": "China VAT (Services)", "rate_pct": "6.0", "supports_reverse_charge": False},
    "US-ZERO": {"label": "US Zero-Tax Default", "rate_pct": "0.0", "supports_reverse_charge": False},
}

_ROUNDING_MAP = {
    "half_up": decimal.ROUND_HALF_UP,
    "half_even": decimal.ROUND_HALF_EVEN,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calculate_line_tax",
        "description": (
            "Compute net, tax, and gross totals for invoice line items in "
            "exclusive or inclusive mode with configurable rounding."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines": {"type": "array", "items": {"type": "object"}},
                "tax_rate_pct": {"type": "number", "minimum": 0, "maximum": 50},
                "mode": {"type": "string", "enum": ["exclusive", "inclusive"], "default": "exclusive"},
                "rounding": {"type": "string", "enum": ["half_up", "half_even"], "default": "half_up"},
            },
            "required": ["lines", "tax_rate_pct"],
        },
    },
    {
        "name": "calculate_regional_invoice",
        "description": (
            "Apply indicative regional VAT/GST rates and optional B2B reverse-charge "
            "rules to produce a full invoice tax breakdown."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "region": {"type": "string"},
                "lines": {"type": "array", "items": {"type": "object"}},
                "b2b_valid_tax_id": {"type": "boolean", "default": False},
                "domestic_supply": {"type": "boolean", "default": False},
                "mode": {"type": "string", "enum": ["exclusive", "inclusive"], "default": "exclusive"},
                "rounding": {"type": "string", "enum": ["half_up", "half_even"], "default": "half_up"},
                "custom_rate_pct": {"type": "number", "minimum": 0, "maximum": 50},
            },
            "required": ["region", "lines"],
        },
    },
    {
        "name": "convert_invoice_currency",
        "description": (
            "Convert invoice line amounts between currencies using a caller-provided "
            "FX rate and report cent reconciliation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines": {"type": "array", "items": {"type": "object"}},
                "from_currency": {"type": "string"},
                "to_currency": {"type": "string"},
                "fx_rate": {"type": "number", "exclusiveMinimum": 0},
                "rounding": {"type": "string", "enum": ["half_up", "half_even"], "default": "half_up"},
            },
            "required": ["lines", "from_currency", "to_currency", "fx_rate"],
        },
    },
    {
        "name": "compare_rounding_modes",
        "description": (
            "Compare half_up versus half_even (banker's) rounding totals across "
            "a batch of invoice line items."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines": {"type": "array", "items": {"type": "object"}},
                "tax_rate_pct": {"type": "number", "minimum": 0, "maximum": 50},
                "mode": {"type": "string", "enum": ["exclusive", "inclusive"], "default": "exclusive"},
            },
            "required": ["lines", "tax_rate_pct"],
        },
    },
]


def _dec(val: Any, name: str, minimum: decimal.Decimal | None = None) -> decimal.Decimal:
    try:
        out = decimal.Decimal(str(val))
    except (decimal.InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be a valid decimal.") from exc
    if not out.is_finite():
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    return out


def _q2(val: decimal.Decimal, rounding_mode: str) -> decimal.Decimal:
    return val.quantize(decimal.Decimal("0.01"), rounding=_ROUNDING_MAP[rounding_mode])


def calculate_line_tax(
    lines: list[dict[str, Any]],
    tax_rate_pct: float,
    mode: str = "exclusive",
    rounding: str = "half_up",
) -> dict[str, Any]:
    """Calculate net, tax, and gross amounts across invoice lines."""
    if not isinstance(lines, list) or not lines:
        raise ValueError("'lines' must be a non-empty list.")
    if mode not in {"exclusive", "inclusive"}:
        raise ValueError(f"Unsupported tax mode: {mode!r}.")
    if rounding not in _ROUNDING_MAP:
        raise ValueError(f"Unsupported rounding mode: {rounding!r}.")
    default_rate = _dec(tax_rate_pct, "tax_rate_pct", decimal.Decimal("0"))
    if default_rate > 50:
        raise ValueError("'tax_rate_pct' must be <= 50.")

    net_total = decimal.Decimal("0.00")
    tax_total = decimal.Decimal("0.00")
    gross_total = decimal.Decimal("0.00")
    items: list[dict[str, Any]] = []

    for idx, line in enumerate(lines):
        if not isinstance(line, dict):
            raise ValueError(f"lines[{idx}] must be an object.")
        desc = str(line.get("description", f"line_{idx + 1}"))
        amt = _dec(line.get("amount", 0), f"lines[{idx}].amount", decimal.Decimal("0"))
        line_rate = (
            _dec(line["tax_rate_pct"], f"lines[{idx}].tax_rate_pct", decimal.Decimal("0"))
            if "tax_rate_pct" in line
            else default_rate
        )
        rate_frac = line_rate / decimal.Decimal("100")

        if mode == "exclusive":
            net = _q2(amt, rounding)
            tax = _q2(net * rate_frac, rounding)
            gross = net + tax
        else:
            gross = _q2(amt, rounding)
            net = _q2(gross / (decimal.Decimal("1") + rate_frac), rounding)
            tax = gross - net

        net_total += net
        tax_total += tax
        gross_total += gross
        items.append(
            {
                "description": desc,
                "tax_rate_pct": float(line_rate),
                "net": float(net),
                "tax": float(tax),
                "gross": float(gross),
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "mode": mode,
        "rounding": rounding,
        "net_total": float(net_total),
        "tax_total": float(tax_total),
        "gross_total": float(gross_total),
        "lines": items,
    }


def calculate_regional_invoice(
    region: str,
    lines: list[dict[str, Any]],
    b2b_valid_tax_id: bool = False,
    domestic_supply: bool = False,
    mode: str = "exclusive",
    rounding: str = "half_up",
    custom_rate_pct: float | None = None,
) -> dict[str, Any]:
    """Compute regional VAT/GST invoice with B2B reverse-charge handling."""
    key = region.upper().strip()
    if custom_rate_pct is not None:
        meta = {"label": f"Custom ({key})", "rate_pct": str(custom_rate_pct), "supports_reverse_charge": True}
    elif key in REGIONAL_TAX_RATES:
        meta = REGIONAL_TAX_RATES[key]
    else:
        raise ValueError(f"Unknown region code: {region!r}.")

    reverse_charge_applied = bool(b2b_valid_tax_id and not domestic_supply and meta["supports_reverse_charge"])
    effective_rate = 0.0 if reverse_charge_applied else float(meta["rate_pct"])

    calc = calculate_line_tax(lines, tax_rate_pct=effective_rate, mode=mode, rounding=rounding)
    note = (
        "Reverse charge applies: customer accounts for VAT/GST."
        if reverse_charge_applied
        else f"Applied standard rate ({effective_rate}%) for {meta['label']}."
    )
    return {
        "plugin_id": PLUGIN_ID,
        "region": key,
        "tax_label": meta["label"],
        "reverse_charge_applied": reverse_charge_applied,
        "effective_tax_rate_pct": effective_rate,
        "note": note,
        "invoice": calc,
    }


def convert_invoice_currency(
    lines: list[dict[str, Any]],
    from_currency: str,
    to_currency: str,
    fx_rate: float,
    rounding: str = "half_up",
) -> dict[str, Any]:
    """Convert invoice line totals across currencies using fx_rate."""
    if not isinstance(lines, list) or not lines:
        raise ValueError("'lines' must be a non-empty list.")
    if rounding not in _ROUNDING_MAP:
        raise ValueError(f"Unsupported rounding mode: {rounding!r}.")
    rate = _dec(fx_rate, "fx_rate", decimal.Decimal("0.0000001"))

    orig_sum = decimal.Decimal("0.00")
    converted_line_sum = decimal.Decimal("0.00")
    out_lines: list[dict[str, Any]] = []

    for idx, line in enumerate(lines):
        amt = _dec(line.get("amount", 0), f"lines[{idx}].amount", decimal.Decimal("0"))
        orig_sum += _q2(amt, rounding)
        conv = _q2(amt * rate, rounding)
        converted_line_sum += conv
        out_lines.append(
            {
                "description": str(line.get("description", f"line_{idx + 1}")),
                "original_amount": float(_q2(amt, rounding)),
                "converted_amount": float(conv),
            }
        )

    converted_total_direct = _q2(orig_sum * rate, rounding)
    rounding_drift = converted_line_sum - converted_total_direct
    return {
        "plugin_id": PLUGIN_ID,
        "from_currency": from_currency.upper().strip(),
        "to_currency": to_currency.upper().strip(),
        "fx_rate": float(rate),
        "original_total": float(orig_sum),
        "converted_sum_of_lines": float(converted_line_sum),
        "converted_total_direct": float(converted_total_direct),
        "rounding_drift": float(rounding_drift),
        "lines": out_lines,
    }


def compare_rounding_modes(
    lines: list[dict[str, Any]],
    tax_rate_pct: float,
    mode: str = "exclusive",
) -> dict[str, Any]:
    """Compare half_up and half_even rounding results across invoice lines."""
    hu = calculate_line_tax(lines, tax_rate_pct=tax_rate_pct, mode=mode, rounding="half_up")
    he = calculate_line_tax(lines, tax_rate_pct=tax_rate_pct, mode=mode, rounding="half_even")
    drift = _dec(hu["gross_total"], "hu") - _dec(he["gross_total"], "he")
    return {
        "plugin_id": PLUGIN_ID,
        "half_up_tax_total": hu["tax_total"],
        "half_even_tax_total": he["tax_total"],
        "half_up_gross_total": hu["gross_total"],
        "half_even_gross_total": he["gross_total"],
        "gross_difference": float(_q2(drift, "half_up")),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "calculate_line_tax":
        return calculate_line_tax(
            lines=args.get("lines", []),
            tax_rate_pct=args.get("tax_rate_pct", 0),
            mode=str(args.get("mode", "exclusive")),
            rounding=str(args.get("rounding", "half_up")),
        )
    if name == "calculate_regional_invoice":
        return calculate_regional_invoice(
            region=str(args.get("region", "")),
            lines=args.get("lines", []),
            b2b_valid_tax_id=bool(args.get("b2b_valid_tax_id", False)),
            domestic_supply=bool(args.get("domestic_supply", False)),
            mode=str(args.get("mode", "exclusive")),
            rounding=str(args.get("rounding", "half_up")),
            custom_rate_pct=args.get("custom_rate_pct"),
        )
    if name == "convert_invoice_currency":
        return convert_invoice_currency(
            lines=args.get("lines", []),
            from_currency=str(args.get("from_currency", "USD")),
            to_currency=str(args.get("to_currency", "EUR")),
            fx_rate=args.get("fx_rate", 1.0),
            rounding=str(args.get("rounding", "half_up")),
        )
    if name == "compare_rounding_modes":
        return compare_rounding_modes(
            lines=args.get("lines", []),
            tax_rate_pct=args.get("tax_rate_pct", 0),
            mode=str(args.get("mode", "exclusive")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Multi-Region VAT/GST Invoice Tax Calculator CLI")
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
