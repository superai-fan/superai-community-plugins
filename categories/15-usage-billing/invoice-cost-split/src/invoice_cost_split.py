"""Invoice Cost Splitter — pure-Python 3.12 stdlib AI bill allocation & chargeback engine."""

from __future__ import annotations

import argparse
import csv
from decimal import Decimal, ROUND_HALF_UP
import io
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-invoice-cost-split"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "allocate_invoice_costs",
        "description": "Allocate an AI invoice across teams using proportional, seat, usage, or tiered rules with tax/discount adjustments and exact reconciliation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "invoice_id": {"type": "string", "default": "INV-DRAFT"},
                "currency": {"type": "string", "default": "USD"},
                "subtotal": {"type": "number", "minimum": 0},
                "discount_amount": {"type": "number", "minimum": 0, "default": 0},
                "discount_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 0},
                "credit_amount": {"type": "number", "minimum": 0, "default": 0},
                "tax_rate": {"type": "number", "minimum": 0, "maximum": 1, "default": 0},
                "method": {
                    "type": "string",
                    "enum": ["proportional", "seat", "usage", "tiered"],
                    "default": "usage",
                },
                "teams": {"type": "array", "items": {"type": "object"}},
                "tiers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["subtotal", "teams"],
        },
    },
    {
        "name": "render_chargeback_statement",
        "description": "Render CSV and Markdown chargeback statements with reconciliation totals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "invoice_id": {"type": "string", "default": "INV-DRAFT"},
                "currency": {"type": "string", "default": "USD"},
                "subtotal": {"type": "number", "minimum": 0},
                "discount_amount": {"type": "number", "minimum": 0, "default": 0},
                "discount_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 0},
                "credit_amount": {"type": "number", "minimum": 0, "default": 0},
                "tax_rate": {"type": "number", "minimum": 0, "maximum": 1, "default": 0},
                "method": {
                    "type": "string",
                    "enum": ["proportional", "seat", "usage", "tiered"],
                    "default": "usage",
                },
                "teams": {"type": "array", "items": {"type": "object"}},
                "tiers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["subtotal", "teams"],
        },
    },
    {
        "name": "validate_allocation_rules",
        "description": "Validate team allocation inputs, rule weights, tax/discount bounds, and report warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtotal": {"type": "number"},
                "discount_pct": {"type": "number", "default": 0},
                "tax_rate": {"type": "number", "default": 0},
                "method": {"type": "string", "default": "usage"},
                "teams": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["subtotal", "teams"],
        },
    },
]

_DEFAULT_TIERS = [
    {"up_to": 1000, "rate": 1.0},
    {"up_to": 5000, "rate": 0.85},
    {"up_to": None, "rate": 0.7},
]


def _num(value: Any, name: str, minimum: float = 0.0) -> float:
    if value is None:
        return minimum
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not math.isfinite(value) or value < minimum:
        raise ValueError(f"{name} must be finite and >= {minimum}")
    return float(value)


def _round_cents(val: float) -> int:
    return int((Decimal(str(val)) * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _allocate_cents_largest_remainder(total_cents: int, weights: list[float]) -> list[int]:
    total_w = sum(weights)
    if total_w <= 0:
        raise ValueError("Total allocation weight must be > 0")
    exact = [total_cents * (w / total_w) for w in weights]
    floors = [int(math.floor(x)) for x in exact]
    remainder = total_cents - sum(floors)
    order = sorted(range(len(exact)), key=lambda i: (-(exact[i] - floors[i]), -weights[i], i))
    for i in range(remainder):
        floors[order[i]] += 1
    return floors


def _tiered_weight(usage: float, tiers: list[dict[str, Any]]) -> float:
    remaining = max(0.0, usage)
    prev_cap = 0.0
    score = 0.0
    for tier in tiers:
        if remaining <= 0:
            break
        cap = tier.get("up_to")
        rate = _num(tier.get("rate", 1.0), "tier.rate", 0.0)
        if cap is None:
            score += remaining * rate
            remaining = 0.0
        else:
            cap_f = _num(cap, "tier.up_to", prev_cap)
            band = max(0.0, cap_f - prev_cap)
            take = min(remaining, band)
            score += take * rate
            remaining -= take
            prev_cap = cap_f
    if remaining > 0:
        score += remaining
    return score


def _compute_weights(method: str, teams: list[dict[str, Any]], tiers: list[dict[str, Any]]) -> list[float]:
    if method == "proportional":
        return [_num(t.get("weight", 0.0), f"{t['name']}.weight", 0.0) for t in teams]
    if method == "seat":
        return [_num(t.get("seats", 0.0), f"{t['name']}.seats", 0.0) for t in teams]
    if method == "usage":
        return [_num(t.get("usage", 0.0), f"{t['name']}.usage", 0.0) for t in teams]
    if method == "tiered":
        return [_tiered_weight(_num(t.get("usage", 0.0), f"{t['name']}.usage", 0.0), tiers) for t in teams]
    raise ValueError(f"Unsupported allocation method: {method!r}")


def _allocate_invoice_costs(args: dict[str, Any]) -> dict[str, Any]:
    invoice_id = str(args.get("invoice_id") or "INV-DRAFT").strip() or "INV-DRAFT"
    currency = str(args.get("currency") or "USD").strip().upper() or "USD"
    subtotal = _num(args.get("subtotal"), "subtotal", 0.0)
    disc_amt = _num(args.get("discount_amount", 0.0), "discount_amount", 0.0)
    disc_pct = _num(args.get("discount_pct", 0.0), "discount_pct", 0.0)
    if disc_pct > 100.0:
        raise ValueError("discount_pct must be <= 100")
    credit = _num(args.get("credit_amount", 0.0), "credit_amount", 0.0)
    tax_rate = _num(args.get("tax_rate", 0.0), "tax_rate", 0.0)
    if tax_rate > 1.0:
        raise ValueError("tax_rate must be a decimal in [0, 1]")
    method = str(args.get("method") or "usage")
    teams_raw = args.get("teams")
    if not isinstance(teams_raw, list) or not teams_raw:
        raise ValueError("'teams' must be a non-empty list of team objects")

    seen: set[str] = set()
    teams: list[dict[str, Any]] = []
    for idx, t in enumerate(teams_raw):
        if not isinstance(t, dict):
            raise ValueError(f"Team at index {idx} must be an object")
        name = str(t.get("name") or "").strip()
        if not name:
            raise ValueError(f"Team at index {idx} requires non-empty 'name'")
        if name in seen:
            raise ValueError(f"Duplicate team name: {name!r}")
        seen.add(name)
        teams.append({**t, "name": name})

    tiers = args.get("tiers") if isinstance(args.get("tiers"), list) and args.get("tiers") else _DEFAULT_TIERS
    weights = _compute_weights(method, teams, tiers)
    if sum(weights) <= 0:
        raise ValueError(f"Team metric weights for method {method!r} must sum to > 0")

    pct_discount = subtotal * (disc_pct / 100.0)
    total_discount = min(subtotal, disc_amt + pct_discount)
    taxable_base = max(0.0, subtotal - total_discount - credit)
    tax_amount = taxable_base * tax_rate
    grand_total = taxable_base + tax_amount

    sub_cents = _round_cents(subtotal)
    disc_cents = _round_cents(subtotal - taxable_base)
    tax_cents = _round_cents(tax_amount)
    total_cents = _round_cents(grand_total)

    alloc_sub = _allocate_cents_largest_remainder(sub_cents, weights)
    alloc_disc = _allocate_cents_largest_remainder(disc_cents, weights)
    alloc_tax = _allocate_cents_largest_remainder(tax_cents, weights)
    alloc_total = _allocate_cents_largest_remainder(total_cents, weights)
    total_w = sum(weights)

    rows = []
    for i, team in enumerate(teams):
        rows.append(
            {
                "team": team["name"],
                "weight": round(weights[i], 4),
                "share_pct": round((weights[i] / total_w) * 100.0, 2),
                "subtotal": round(alloc_sub[i] / 100.0, 2),
                "discount_and_credits": round(alloc_disc[i] / 100.0, 2),
                "tax": round(alloc_tax[i] / 100.0, 2),
                "total": round(alloc_total[i] / 100.0, 2),
            }
        )

    allocated_sum = round(sum(alloc_total) / 100.0, 2)
    expected_total = round(total_cents / 100.0, 2)
    diff = round(allocated_sum - expected_total, 2)
    return {
        "invoice_id": invoice_id,
        "currency": currency,
        "method": method,
        "summary": {
            "subtotal": round(sub_cents / 100.0, 2),
            "discount_amount": round(disc_amt, 2),
            "discount_pct": disc_pct,
            "credit_amount": round(credit, 2),
            "discount_and_credits_total": round(disc_cents / 100.0, 2),
            "taxable_base": round(taxable_base, 2),
            "tax_rate": tax_rate,
            "tax_amount": round(tax_cents / 100.0, 2),
            "grand_total": expected_total,
        },
        "reconciliation": {
            "expected_total": expected_total,
            "allocated_sum": allocated_sum,
            "difference": diff,
            "balanced": diff == 0.0,
        },
        "allocations": rows,
    }


def _render_chargeback_statement(args: dict[str, Any]) -> dict[str, Any]:
    alloc = _allocate_invoice_costs(args)
    cur = alloc["currency"]
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["invoice_id", "team", "currency", "method", "share_pct", "subtotal", "discount_and_credits", "tax", "total"])
    for row in alloc["allocations"]:
        writer.writerow(
            [
                alloc["invoice_id"],
                row["team"],
                cur,
                alloc["method"],
                f"{row['share_pct']:.2f}",
                f"{row['subtotal']:.2f}",
                f"{row['discount_and_credits']:.2f}",
                f"{row['tax']:.2f}",
                f"{row['total']:.2f}",
            ]
        )

    s = alloc["summary"]
    rec = alloc["reconciliation"]
    md_lines = [
        f"# Chargeback Statement — `{alloc['invoice_id']}`",
        "",
        f"- **Currency**: `{cur}` | **Method**: `{alloc['method']}` | **Tax Rate**: `{s['tax_rate'] * 100:.2f}%`",
        f"- **Subtotal**: `{s['subtotal']:.2f}` | **Discounts & Credits**: `-{s['discount_and_credits_total']:.2f}` | **Tax**: `{s['tax_amount']:.2f}` | **Grand Total**: **`{s['grand_total']:.2f} {cur}`**",
        "",
        f"| Team | Share % | Subtotal | Discounts/Credits | Tax | Total ({cur}) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in alloc["allocations"]:
        md_lines.append(
            f"| `{row['team']}` | {row['share_pct']:.2f}% | {row['subtotal']:.2f} | "
            f"-{row['discount_and_credits']:.2f} | {row['tax']:.2f} | {row['total']:.2f} |"
        )
    md_lines.extend(
        [
            "",
            f"**Reconciliation**: allocated `{rec['allocated_sum']:.2f}` vs expected `{rec['expected_total']:.2f}` "
            f"(diff `{rec['difference']:.2f}`, balanced=`{rec['balanced']}`).",
        ]
    )

    return {
        "invoice_id": alloc["invoice_id"],
        "csv": buf.getvalue(),
        "markdown": "\n".join(md_lines),
        "reconciliation": rec,
        "summary": s,
    }


def _validate_allocation_rules(args: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    method = str(args.get("method") or "usage")
    if method not in {"proportional", "seat", "usage", "tiered"}:
        errors.append(f"Invalid method: {method!r}")
    subtotal = args.get("subtotal")
    if isinstance(subtotal, bool) or not isinstance(subtotal, (int, float)) or subtotal < 0:
        errors.append("subtotal must be a non-negative number")
    tax_rate = args.get("tax_rate", 0.0)
    if isinstance(tax_rate, bool) or not isinstance(tax_rate, (int, float)) or not (0 <= tax_rate <= 1):
        errors.append("tax_rate must be a decimal between 0 and 1")
    disc_pct = args.get("discount_pct", 0.0)
    if isinstance(disc_pct, bool) or not isinstance(disc_pct, (int, float)) or not (0 <= disc_pct <= 100):
        errors.append("discount_pct must be between 0 and 100")

    teams = args.get("teams")
    if not isinstance(teams, list) or not teams:
        errors.append("teams must be a non-empty list")
    else:
        seen: set[str] = set()
        zero_weight_teams: list[str] = []
        field_key = {"proportional": "weight", "seat": "seats", "usage": "usage", "tiered": "usage"}.get(method, "usage")
        for idx, t in enumerate(teams):
            if not isinstance(t, dict):
                errors.append(f"teams[{idx}] must be an object")
                continue
            name = str(t.get("name") or "").strip()
            if not name:
                errors.append(f"teams[{idx}] missing name")
            elif name in seen:
                errors.append(f"Duplicate team name: {name!r}")
            seen.add(name)
            val = t.get(field_key, 0)
            if isinstance(val, bool) or not isinstance(val, (int, float)) or val < 0:
                errors.append(f"Team {name or idx} has invalid {field_key}")
            elif val == 0:
                zero_weight_teams.append(name or str(idx))
        if zero_weight_teams:
            warnings.append(f"Zero {field_key} for team(s): {', '.join(zero_weight_teams)}")
        if len(zero_weight_teams) == len(teams):
            errors.append(f"All teams have zero {field_key}")

    return {"valid": len(errors) == 0, "errors": errors, "warnings": warnings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "allocate_invoice_costs":
            return {"ok": True, "result": _allocate_invoice_costs(args)}
        if tool_name == "render_chargeback_statement":
            return {"ok": True, "result": _render_chargeback_statement(args)}
        if tool_name == "validate_allocation_rules":
            return {"ok": True, "result": _validate_allocation_rules(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name!r}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Invoice Cost Splitter CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        parsed = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 2
    res = handle_tool(args.tool, parsed)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
