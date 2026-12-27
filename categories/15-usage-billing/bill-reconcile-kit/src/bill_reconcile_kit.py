"""Provider Usage vs Invoice Reconciler (superai-bill-reconcile-kit).

Pure Python 3.12 stdlib MCP plugin reconciling raw provider usage logs against
vendor invoice lines with exact Decimal arithmetic.
"""

from __future__ import annotations

import argparse
import decimal
import json
import sys
from typing import Any

PLUGIN_ID = "superai-bill-reconcile-kit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "reconcile_usage_and_invoice",
        "description": (
            "Reconcile raw usage logs against invoice line items by SKU, flagging "
            "rate mismatches, quantity mismatches, rounding drift, and unexplained charges."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "usage_logs": {"type": "array", "items": {"type": "object"}},
                "invoice_lines": {"type": "array", "items": {"type": "object"}},
                "contract_rates": {"type": "object"},
                "rounding_tolerance_usd": {"type": "number", "minimum": 0, "default": 0.05},
                "quantity_tolerance_ratio": {"type": "number", "minimum": 0, "default": 0.005},
            },
            "required": ["usage_logs", "invoice_lines"],
        },
    },
    {
        "name": "detect_duplicate_invoice_lines",
        "description": (
            "Identify duplicate SKU lines or overlapping billing period charges "
            "within a vendor invoice."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "invoice_lines": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["invoice_lines"],
        },
    },
    {
        "name": "verify_credit_applications",
        "description": (
            "Verify that expected promotional, free-tier, or committed credits "
            "were applied properly to an invoice."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "expected_credits": {"type": "array", "items": {"type": "object"}},
                "applied_credits": {"type": "array", "items": {"type": "object"}},
                "tolerance_usd": {"type": "number", "minimum": 0, "default": 0.01},
            },
            "required": ["expected_credits", "applied_credits"],
        },
    },
    {
        "name": "generate_dispute_packet",
        "description": (
            "Run reconciliation, duplicate SKU detection, and credit verification "
            "into a structured dispute summary packet."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "invoice_id": {"type": "string", "default": "INV-UNKNOWN"},
                "usage_logs": {"type": "array", "items": {"type": "object"}},
                "invoice_lines": {"type": "array", "items": {"type": "object"}},
                "contract_rates": {"type": "object"},
                "expected_credits": {"type": "array", "items": {"type": "object"}},
                "applied_credits": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["usage_logs", "invoice_lines"],
        },
    },
]


def _dec(val: Any, name: str) -> decimal.Decimal:
    try:
        out = decimal.Decimal(str(val))
    except (decimal.InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be a valid decimal.") from exc
    if not out.is_finite():
        raise ValueError(f"Field '{name}' must be finite.")
    return out


def _money(val: decimal.Decimal) -> float:
    return float(val.quantize(decimal.Decimal("0.0001"), rounding=decimal.ROUND_HALF_UP))


def reconcile_usage_and_invoice(
    usage_logs: list[dict[str, Any]],
    invoice_lines: list[dict[str, Any]],
    contract_rates: dict[str, float] | None = None,
    rounding_tolerance_usd: float = 0.05,
    quantity_tolerance_ratio: float = 0.005,
) -> dict[str, Any]:
    """Reconcile aggregated usage logs against vendor invoice line items."""
    if not isinstance(usage_logs, list) or not isinstance(invoice_lines, list):
        raise ValueError("'usage_logs' and 'invoice_lines' must be lists.")
    round_tol = _dec(rounding_tolerance_usd, "rounding_tolerance_usd")
    qty_tol = _dec(quantity_tolerance_ratio, "quantity_tolerance_ratio")
    rates = {str(k): _dec(v, f"contract_rates.{k}") for k, v in (contract_rates or {}).items()}

    usage_by_sku: dict[str, dict[str, decimal.Decimal]] = {}
    for idx, log in enumerate(usage_logs):
        if not isinstance(log, dict) or "sku" not in log:
            raise ValueError(f"usage_logs[{idx}] must include 'sku'.")
        sku = str(log["sku"]).strip()
        qty = _dec(log.get("quantity", 0), f"usage_logs[{idx}].quantity")
        unit_rate = _dec(log.get("unit_rate", rates.get(sku, 0)), f"usage_logs[{idx}].unit_rate")
        bucket = usage_by_sku.setdefault(
            sku,
            {"quantity": decimal.Decimal("0"), "cost": decimal.Decimal("0")},
        )
        bucket["quantity"] += qty
        rate_to_use = rates.get(sku, unit_rate)
        bucket["cost"] += qty * rate_to_use

    inv_by_sku: dict[str, dict[str, decimal.Decimal]] = {}
    for idx, line in enumerate(invoice_lines):
        if not isinstance(line, dict) or "sku" not in line:
            raise ValueError(f"invoice_lines[{idx}] must include 'sku'.")
        sku = str(line["sku"]).strip()
        qty = _dec(line.get("quantity", 0), f"invoice_lines[{idx}].quantity")
        amount = _dec(line.get("amount_usd", 0), f"invoice_lines[{idx}].amount_usd")
        bucket = inv_by_sku.setdefault(
            sku,
            {"quantity": decimal.Decimal("0"), "amount": decimal.Decimal("0")},
        )
        bucket["quantity"] += qty
        bucket["amount"] += amount

    all_skus = sorted(set(usage_by_sku.keys()) | set(inv_by_sku.keys()))
    discrepancies: list[dict[str, Any]] = []
    expected_total = decimal.Decimal("0")
    invoiced_total = decimal.Decimal("0")

    for sku in all_skus:
        u = usage_by_sku.get(sku)
        inv = inv_by_sku.get(sku)
        u_qty = u["quantity"] if u else decimal.Decimal("0")
        u_cost = u["cost"] if u else decimal.Decimal("0")
        i_qty = inv["quantity"] if inv else decimal.Decimal("0")
        i_amt = inv["amount"] if inv else decimal.Decimal("0")
        expected_total += u_cost
        invoiced_total += i_amt

        variance = i_amt - u_cost
        if u is None and i_amt > round_tol:
            discrepancies.append(
                {
                    "sku": sku,
                    "issue": "unexplained_charge",
                    "expected_usd": 0.0,
                    "invoiced_usd": _money(i_amt),
                    "variance_usd": _money(variance),
                }
            )
            continue
        if inv is None and u_cost > round_tol:
            discrepancies.append(
                {
                    "sku": sku,
                    "issue": "unbilled_usage",
                    "expected_usd": _money(u_cost),
                    "invoiced_usd": 0.0,
                    "variance_usd": _money(variance),
                }
            )
            continue

        if abs(variance) <= round_tol and abs(variance) > 0:
            discrepancies.append(
                {
                    "sku": sku,
                    "issue": "rounding_drift",
                    "expected_usd": _money(u_cost),
                    "invoiced_usd": _money(i_amt),
                    "variance_usd": _money(variance),
                }
            )
            continue

        if abs(variance) > round_tol:
            qty_diff_ratio = (abs(i_qty - u_qty) / u_qty) if u_qty > 0 else decimal.Decimal("1")
            if qty_diff_ratio > qty_tol:
                issue = "quantity_mismatch"
            else:
                issue = "rate_mismatch"
            discrepancies.append(
                {
                    "sku": sku,
                    "issue": issue,
                    "expected_quantity": _money(u_qty),
                    "invoiced_quantity": _money(i_qty),
                    "expected_usd": _money(u_cost),
                    "invoiced_usd": _money(i_amt),
                    "variance_usd": _money(variance),
                }
            )

    net_variance = invoiced_total - expected_total
    material = [d for d in discrepancies if d["issue"] != "rounding_drift"]
    return {
        "plugin_id": PLUGIN_ID,
        "skus_checked": len(all_skus),
        "expected_total_usd": _money(expected_total),
        "invoiced_total_usd": _money(invoiced_total),
        "net_variance_usd": _money(net_variance),
        "reconciled": len(material) == 0,
        "material_discrepancy_count": len(material),
        "discrepancies": discrepancies,
    }


def detect_duplicate_invoice_lines(invoice_lines: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect exact duplicate SKU lines or duplicate line IDs in an invoice."""
    if not isinstance(invoice_lines, list):
        raise ValueError("'invoice_lines' must be a list.")

    seen_signatures: dict[tuple[str, str, str, str], int] = {}
    duplicates: list[dict[str, Any]] = []
    duplicate_total = decimal.Decimal("0")

    for idx, line in enumerate(invoice_lines):
        if not isinstance(line, dict) or "sku" not in line:
            raise ValueError(f"invoice_lines[{idx}] must include 'sku'.")
        sku = str(line["sku"]).strip()
        qty = str(_dec(line.get("quantity", 0), f"invoice_lines[{idx}].quantity"))
        amt_d = _dec(line.get("amount_usd", 0), f"invoice_lines[{idx}].amount_usd")
        period = str(line.get("period", "")).strip()
        sig = (sku, qty, str(amt_d), period)
        if sig in seen_signatures:
            duplicates.append(
                {
                    "sku": sku,
                    "line_index": idx,
                    "duplicates_line_index": seen_signatures[sig],
                    "period": period or None,
                    "amount_usd": _money(amt_d),
                }
            )
            duplicate_total += amt_d
        else:
            seen_signatures[sig] = idx

    return {
        "plugin_id": PLUGIN_ID,
        "lines_checked": len(invoice_lines),
        "duplicate_count": len(duplicates),
        "duplicate_overcharge_usd": _money(duplicate_total),
        "duplicates": duplicates,
    }


def verify_credit_applications(
    expected_credits: list[dict[str, Any]],
    applied_credits: list[dict[str, Any]],
    tolerance_usd: float = 0.01,
) -> dict[str, Any]:
    """Verify expected credits against actual invoice credit line items."""
    if not isinstance(expected_credits, list) or not isinstance(applied_credits, list):
        raise ValueError("'expected_credits' and 'applied_credits' must be lists.")
    tol = _dec(tolerance_usd, "tolerance_usd")

    exp_map: dict[str, decimal.Decimal] = {}
    for idx, c in enumerate(expected_credits):
        cid = str(c.get("credit_id", f"expected_{idx}"))
        exp_map[cid] = exp_map.get(cid, decimal.Decimal("0")) + _dec(c.get("amount_usd", 0), f"expected[{idx}]")

    app_map: dict[str, decimal.Decimal] = {}
    for idx, c in enumerate(applied_credits):
        cid = str(c.get("credit_id", f"applied_{idx}"))
        app_map[cid] = app_map.get(cid, decimal.Decimal("0")) + _dec(c.get("amount_usd", 0), f"applied[{idx}]")

    all_ids = sorted(set(exp_map.keys()) | set(app_map.keys()))
    issues: list[dict[str, Any]] = []
    shortfall = decimal.Decimal("0")

    for cid in all_ids:
        e = exp_map.get(cid, decimal.Decimal("0"))
        a = app_map.get(cid, decimal.Decimal("0"))
        diff = e - a
        if abs(diff) > tol:
            if cid not in app_map:
                kind = "missing_credit"
            elif cid not in exp_map:
                kind = "unexpected_credit"
            elif diff > 0:
                kind = "under_applied_credit"
            else:
                kind = "over_applied_credit"
            if diff > 0:
                shortfall += diff
            issues.append(
                {
                    "credit_id": cid,
                    "issue": kind,
                    "expected_usd": _money(e),
                    "applied_usd": _money(a),
                    "shortfall_usd": _money(diff),
                }
            )

    return {
        "plugin_id": PLUGIN_ID,
        "credits_checked": len(all_ids),
        "verified": len(issues) == 0,
        "total_credit_shortfall_usd": _money(shortfall),
        "issues": issues,
    }


def generate_dispute_packet(
    usage_logs: list[dict[str, Any]],
    invoice_lines: list[dict[str, Any]],
    invoice_id: str = "INV-UNKNOWN",
    contract_rates: dict[str, float] | None = None,
    expected_credits: list[dict[str, Any]] | None = None,
    applied_credits: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assemble a vendor dispute summary across reconciliation, dupes, and credits."""
    recon = reconcile_usage_and_invoice(usage_logs, invoice_lines, contract_rates=contract_rates)
    dupes = detect_duplicate_invoice_lines(invoice_lines)
    credits = (
        verify_credit_applications(expected_credits or [], applied_credits or [])
        if (expected_credits is not None or applied_credits is not None)
        else None
    )

    overcharge_from_recon = sum(
        Decimal_val for d in recon["discrepancies"]
        if d["issue"] in {"rate_mismatch", "quantity_mismatch", "unexplained_charge"}
        and (Decimal_val := float(d["variance_usd"])) > 0
    )
    credit_shortfall = credits["total_credit_shortfall_usd"] if credits else 0.0
    total_disputed = overcharge_from_recon + credit_shortfall

    return {
        "plugin_id": PLUGIN_ID,
        "invoice_id": str(invoice_id),
        "dispute_required": total_disputed > 0 or dupes["duplicate_count"] > 0,
        "total_disputed_usd": round(total_disputed, 4),
        "reconciliation": recon,
        "duplicate_lines": dupes,
        "credit_verification": credits,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "reconcile_usage_and_invoice":
        return reconcile_usage_and_invoice(
            usage_logs=args.get("usage_logs", []),
            invoice_lines=args.get("invoice_lines", []),
            contract_rates=args.get("contract_rates"),
            rounding_tolerance_usd=float(args.get("rounding_tolerance_usd", 0.05)),
            quantity_tolerance_ratio=float(args.get("quantity_tolerance_ratio", 0.005)),
        )
    if name == "detect_duplicate_invoice_lines":
        return detect_duplicate_invoice_lines(invoice_lines=args.get("invoice_lines", []))
    if name == "verify_credit_applications":
        return verify_credit_applications(
            expected_credits=args.get("expected_credits", []),
            applied_credits=args.get("applied_credits", []),
            tolerance_usd=float(args.get("tolerance_usd", 0.01)),
        )
    if name == "generate_dispute_packet":
        return generate_dispute_packet(
            usage_logs=args.get("usage_logs", []),
            invoice_lines=args.get("invoice_lines", []),
            invoice_id=str(args.get("invoice_id", "INV-UNKNOWN")),
            contract_rates=args.get("contract_rates"),
            expected_credits=args.get("expected_credits"),
            applied_credits=args.get("applied_credits"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Provider Usage vs Invoice Reconciler CLI")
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
