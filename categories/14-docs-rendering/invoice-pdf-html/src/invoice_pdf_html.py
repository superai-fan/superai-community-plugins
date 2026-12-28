"""Print-Ready Invoice & Quote HTML Engine (可打印报价单与对账单排版引擎).

Pure Python 3.12 standard-library plugin providing:
- Exact Decimal arithmetic for line items, discounts, tax rates, and shipping
- Invoice/quote arithmetic verification against claimed totals
- Zero-CDN A4 print-ready HTML rendering (invoice, quote, purchase_order)
- Bilingual EN/ZH/both headers and compact Markdown summary output
"""

from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-invoice-pdf-html"

_Q = Decimal("0.01")
_CURRENCY_SYMBOLS = {"USD": "$", "CNY": "¥", "EUR": "€", "GBP": "£", "JPY": "¥"}

_DOC_TITLES: dict[str, dict[str, str]] = {
    "invoice": {"en": "INVOICE", "zh": "账单 / 对账单", "bilingual": "INVOICE / 对账单"},
    "quote": {"en": "QUOTATION", "zh": "报价单", "bilingual": "QUOTATION / 报价单"},
    "purchase_order": {"en": "PURCHASE ORDER", "zh": "采购订单", "bilingual": "PURCHASE ORDER / 采购订单"},
}

_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "seller": "From", "buyer": "Bill To", "doc_no": "Document #", "issue_date": "Issue Date",
        "due_date": "Due Date", "desc": "Description", "qty": "Qty", "unit": "Unit Price",
        "disc": "Discount", "tax": "Tax", "amount": "Line Total", "subtotal": "Subtotal",
        "discount_total": "Discounts", "tax_total": "Tax Total", "shipping": "Shipping",
        "grand_total": "Grand Total", "notes": "Terms & Notes",
    },
    "zh": {
        "seller": "开票方", "buyer": "客户", "doc_no": "单据编号", "issue_date": "开具日期",
        "due_date": "到期日期", "desc": "项目说明", "qty": "数量", "unit": "单价",
        "disc": "折扣", "tax": "税率", "amount": "小计", "subtotal": "税前小计",
        "discount_total": "折扣合计", "tax_total": "税额合计", "shipping": "运费/杂费",
        "grand_total": "应付总额", "notes": "条款与备注",
    },
    "bilingual": {
        "seller": "From / 开票方", "buyer": "Bill To / 客户", "doc_no": "Doc # / 编号",
        "issue_date": "Issue Date / 日期", "due_date": "Due Date / 到期日",
        "desc": "Description / 项目", "qty": "Qty / 数量", "unit": "Unit Price / 单价",
        "disc": "Discount / 折扣", "tax": "Tax / 税率", "amount": "Amount / 金额",
        "subtotal": "Subtotal / 税前小计", "discount_total": "Discount / 折扣合计",
        "tax_total": "Tax / 税额合计", "shipping": "Shipping / 运费",
        "grand_total": "Grand Total / 总额", "notes": "Terms & Notes / 条款与备注",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calculate_invoice_totals",
        "description": "Compute exact Decimal line-item subtotals, discounts, taxes, and grand total.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "currency": {"type": "string", "default": "USD"},
                "tax_rate": {"type": "number", "default": 0.0},
                "global_discount": {"type": "number", "default": 0.0},
                "shipping": {"type": "number", "default": 0.0},
            },
            "required": ["items"],
        },
    },
    {
        "name": "verify_invoice_arithmetic",
        "description": "Audit claimed subtotal, discount, tax, and total against exact Decimal sums.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "invoice": {"type": "object"},
                "tolerance": {"type": "number", "default": 0.01},
            },
            "required": ["invoice"],
        },
    },
    {
        "name": "render_invoice_html",
        "description": "Render a zero-CDN A4 print-ready HTML invoice, quote, or purchase order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "invoice": {"type": "object"},
                "doc_type": {"type": "string", "enum": ["invoice", "quote", "purchase_order"], "default": "invoice"},
                "language": {"type": "string", "enum": ["en", "zh", "bilingual"], "default": "bilingual"},
                "accent_color": {"type": "string", "default": "#163a5f"},
            },
            "required": ["invoice"],
        },
    },
    {
        "name": "format_invoice_summary",
        "description": "Produce a compact Markdown ledger summary for an invoice or quote.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "invoice": {"type": "object"},
                "doc_type": {"type": "string", "enum": ["invoice", "quote", "purchase_order"], "default": "invoice"},
            },
            "required": ["invoice"],
        },
    },
]


def _dec(raw: Any, default: str = "0") -> Decimal:
    if raw is None or raw == "":
        return Decimal(default)
    try:
        return Decimal(str(raw).replace(",", "").strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid numeric value: {raw!r}") from exc


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_Q, rounding=ROUND_HALF_UP)


def _money_str(value: Decimal, currency: str) -> str:
    sym = _CURRENCY_SYMBOLS.get(currency.upper(), f"{currency.upper()} ")
    return f"{sym}{_q2(value):,.2f}"


def calculate_invoice_totals(
    items: list[dict[str, Any]],
    currency: str = "USD",
    tax_rate: Any = 0.0,
    global_discount: Any = 0.0,
    shipping: Any = 0.0,
) -> dict[str, Any]:
    """Compute exact Decimal totals for invoice line items."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")

    default_tax = _dec(tax_rate)
    if default_tax < 0 or default_tax > 1:
        raise ValueError("tax_rate must be a fraction between 0 and 1")
    glob_disc = _dec(global_discount)
    ship_fee = _dec(shipping)
    if glob_disc < 0 or ship_fee < 0:
        raise ValueError("global_discount and shipping must be non-negative")

    computed_lines: list[dict[str, Any]] = []
    raw_subtotal = Decimal("0")
    line_disc_total = Decimal("0")
    line_tax_total = Decimal("0")

    for idx, item in enumerate(items, start=1):
        desc = str(item.get("description", f"Item {idx}")).strip()
        qty = _dec(item.get("qty", 1), "1")
        unit_price = _dec(item.get("unit_price", 0), "0")
        if qty < 0 or unit_price < 0:
            raise ValueError(f"Line {idx}: qty and unit_price must be non-negative")

        disc_rate = _dec(item.get("discount_rate", 0), "0")
        disc_amt_fixed = _dec(item.get("discount", 0), "0")
        if disc_rate < 0 or disc_rate > 1 or disc_amt_fixed < 0:
            raise ValueError(f"Line {idx}: invalid discount")

        item_tax_rate = _dec(item.get("tax_rate"), str(default_tax)) if item.get("tax_rate") is not None else default_tax
        if item_tax_rate < 0 or item_tax_rate > 1:
            raise ValueError(f"Line {idx}: tax_rate must be between 0 and 1")

        gross = _q2(qty * unit_price)
        disc_amt = _q2(gross * disc_rate + disc_amt_fixed)
        if disc_amt > gross:
            disc_amt = gross
        net = gross - disc_amt
        tax_amt = _q2(net * item_tax_rate)
        line_total = net + tax_amt

        raw_subtotal += gross
        line_disc_total += disc_amt
        line_tax_total += tax_amt

        computed_lines.append(
            {
                "index": idx,
                "sku": str(item.get("sku", "")).strip(),
                "description": desc,
                "qty": str(qty),
                "unit_price": f"{_q2(unit_price):.2f}",
                "gross": f"{gross:.2f}",
                "discount": f"{disc_amt:.2f}",
                "net": f"{net:.2f}",
                "tax_rate": f"{item_tax_rate:.4f}",
                "tax_amount": f"{tax_amt:.2f}",
                "line_total": f"{line_total:.2f}",
            }
        )

    total_discount = _q2(line_disc_total + glob_disc)
    taxable_after_glob = max(Decimal("0"), raw_subtotal - total_discount)
    if glob_disc > 0 and raw_subtotal > line_disc_total:
        ratio = taxable_after_glob / (raw_subtotal - line_disc_total)
        adjusted_tax = _q2(line_tax_total * ratio)
    else:
        adjusted_tax = _q2(line_tax_total)

    grand_total = _q2(taxable_after_glob + adjusted_tax + ship_fee)
    cur = currency.upper().strip() or "USD"

    return {
        "currency": cur,
        "item_count": len(computed_lines),
        "subtotal": f"{_q2(raw_subtotal):.2f}",
        "discount_total": f"{total_discount:.2f}",
        "tax_total": f"{adjusted_tax:.2f}",
        "shipping": f"{_q2(ship_fee):.2f}",
        "grand_total": f"{grand_total:.2f}",
        "grand_total_formatted": _money_str(grand_total, cur),
        "items": computed_lines,
    }


def verify_invoice_arithmetic(invoice: dict[str, Any], tolerance: Any = 0.01) -> dict[str, Any]:
    """Compare claimed invoice totals against exact Decimal recomputation."""
    if not isinstance(invoice, dict):
        raise ValueError("invoice must be a dict")
    tol = _dec(tolerance, "0.01")
    recomputed = calculate_invoice_totals(
        items=invoice.get("items", []),
        currency=str(invoice.get("currency", "USD")),
        tax_rate=invoice.get("tax_rate", 0.0),
        global_discount=invoice.get("global_discount", 0.0),
        shipping=invoice.get("shipping", 0.0),
    )

    discrepancies: list[dict[str, str]] = []
    checks = (
        ("claimed_subtotal", "subtotal"),
        ("claimed_discount_total", "discount_total"),
        ("claimed_tax_total", "tax_total"),
        ("claimed_grand_total", "grand_total"),
    )
    checked_fields: list[str] = []
    for claimed_key, expected_key in checks:
        if claimed_key in invoice and invoice[claimed_key] is not None:
            checked_fields.append(claimed_key)
            claimed_val = _q2(_dec(invoice[claimed_key]))
            expected_val = _dec(recomputed[expected_key])
            diff = claimed_val - expected_val
            if abs(diff) > tol:
                discrepancies.append(
                    {
                        "field": claimed_key,
                        "claimed": f"{claimed_val:.2f}",
                        "expected": f"{expected_val:.2f}",
                        "difference": f"{diff:+.2f}",
                    }
                )

    return {
        "valid": len(discrepancies) == 0,
        "checked_fields": checked_fields,
        "discrepancies": discrepancies,
        "recomputed": recomputed,
    }


def render_invoice_html(
    invoice: dict[str, Any],
    doc_type: str = "invoice",
    language: str = "bilingual",
    accent_color: str = "#163a5f",
) -> dict[str, Any]:
    """Render a zero-CDN, A4 print-ready HTML invoice, quote, or purchase order."""
    if doc_type not in _DOC_TITLES:
        raise ValueError(f"Unsupported doc_type: {doc_type}")
    if language not in _LABELS:
        raise ValueError(f"Unsupported language: {language}")

    accent = accent_color if accent_color.startswith("#") and len(accent_color) in (4, 7) else "#163a5f"
    calc = calculate_invoice_totals(
        items=invoice.get("items", []),
        currency=str(invoice.get("currency", "USD")),
        tax_rate=invoice.get("tax_rate", 0.0),
        global_discount=invoice.get("global_discount", 0.0),
        shipping=invoice.get("shipping", 0.0),
    )
    cur = calc["currency"]
    lbl = _LABELS[language]
    heading = _DOC_TITLES[doc_type][language]

    doc_no = html.escape(str(invoice.get("number", "DOC-2026-001")))
    issue_date = html.escape(str(invoice.get("issue_date", "2026-12-26")))
    due_date = html.escape(str(invoice.get("due_date", "Net 30")))
    seller = invoice.get("seller") or {}
    buyer = invoice.get("buyer") or {}
    notes = html.escape(str(invoice.get("notes", "")))

    def _party_html(party: dict[str, Any]) -> str:
        parts = [f"<strong>{html.escape(str(party.get('name', 'N/A')))}</strong>"]
        for k in ("address", "tax_id", "email"):
            if party.get(k):
                parts.append(f"<div>{html.escape(str(party[k]))}</div>")
        return "".join(parts)

    rows_html: list[str] = []
    for line in calc["items"]:
        pct_str = f"{(_dec(line['tax_rate']) * 100):.1f}%"
        rows_html.append(
            "<tr>"
            f"<td>{html.escape(line['description'])}</td>"
            f'<td class="num">{html.escape(line["qty"])}</td>'
            f'<td class="num">{html.escape(_money_str(_dec(line["unit_price"]), cur))}</td>'
            f'<td class="num">{html.escape(_money_str(_dec(line["discount"]), cur))}</td>'
            f'<td class="num">{html.escape(pct_str)}</td>'
            f'<td class="num">{html.escape(_money_str(_dec(line["line_total"]), cur))}</td>'
            "</tr>"
        )

    css = f"""
    @page {{ size: A4; margin: 16mm; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; color: #0f172a; background: #f8fafc; }}
    .sheet {{ max-width: 820px; margin: 24px auto; background: #ffffff; border: 1px solid #cbd5e1; padding: 36px 40px; }}
    .top {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px solid {accent}; padding-bottom: 16px; margin-bottom: 24px; }}
    h1 {{ margin: 0; color: {accent}; font-size: 1.65rem; letter-spacing: 0.03em; }}
    .meta {{ text-align: right; font-size: 0.9rem; line-height: 1.6; }}
    .parties {{ display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin-bottom: 24px; font-size: 0.92rem; }}
    .party h3 {{ margin: 0 0 6px 0; font-size: 0.85rem; text-transform: uppercase; color: {accent}; }}
    table {{ width: 100%; border-collapse: collapse; margin-bottom: 20px; font-size: 0.9rem; }}
    th {{ background: {accent}; color: #ffffff; padding: 9px 10px; text-align: left; }}
    th.num, td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    td {{ border-bottom: 1px solid #e2e8f0; padding: 9px 10px; }}
    .totals {{ margin-left: auto; width: 320px; font-size: 0.92rem; }}
    .totals .row {{ display: flex; justify-content: space-between; padding: 5px 0; border-bottom: 1px solid #e2e8f0; }}
    .totals .grand {{ font-size: 1.12rem; font-weight: 700; color: {accent}; border-top: 2px solid {accent}; border-bottom: none; padding-top: 10px; margin-top: 4px; }}
    .notes {{ margin-top: 24px; padding-top: 12px; border-top: 1px solid #cbd5e1; font-size: 0.85rem; color: #475569; }}
    @media print {{ body {{ background: #ffffff; }} .sheet {{ border: none; margin: 0; padding: 0; max-width: none; }} }}
    """

    notes_html = f'<div class="notes"><strong>{html.escape(lbl["notes"])}</strong><p>{notes}</p></div>' if notes else ""
    doc = (
        f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><title>{html.escape(heading)} {doc_no}</title>'
        f"<style>{css}</style></head><body><div class=\"sheet\">"
        f'<div class="top"><h1>{html.escape(heading)}</h1>'
        f'<div class="meta"><div><strong>{html.escape(lbl["doc_no"])}:</strong> {doc_no}</div>'
        f'<div><strong>{html.escape(lbl["issue_date"])}:</strong> {issue_date}</div>'
        f'<div><strong>{html.escape(lbl["due_date"])}:</strong> {due_date}</div></div></div>'
        f'<div class="parties"><div class="party"><h3>{html.escape(lbl["seller"])}</h3>{_party_html(seller)}</div>'
        f'<div class="party"><h3>{html.escape(lbl["buyer"])}</h3>{_party_html(buyer)}</div></div>'
        f"<table><thead><tr><th>{html.escape(lbl['desc'])}</th><th class=\"num\">{html.escape(lbl['qty'])}</th>"
        f"<th class=\"num\">{html.escape(lbl['unit'])}</th><th class=\"num\">{html.escape(lbl['disc'])}</th>"
        f"<th class=\"num\">{html.escape(lbl['tax'])}</th><th class=\"num\">{html.escape(lbl['amount'])}</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table>"
        f'<div class="totals">'
        f'<div class="row"><span>{html.escape(lbl["subtotal"])}</span><span>{html.escape(_money_str(_dec(calc["subtotal"]), cur))}</span></div>'
        f'<div class="row"><span>{html.escape(lbl["discount_total"])}</span><span>-{html.escape(_money_str(_dec(calc["discount_total"]), cur))}</span></div>'
        f'<div class="row"><span>{html.escape(lbl["tax_total"])}</span><span>{html.escape(_money_str(_dec(calc["tax_total"]), cur))}</span></div>'
        f'<div class="row"><span>{html.escape(lbl["shipping"])}</span><span>{html.escape(_money_str(_dec(calc["shipping"]), cur))}</span></div>'
        f'<div class="row grand"><span>{html.escape(lbl["grand_total"])}</span><span>{html.escape(calc["grand_total_formatted"])}</span></div>'
        f"</div>{notes_html}</div></body></html>"
    )
    return {
        "doc_type": doc_type,
        "language": language,
        "currency": cur,
        "grand_total": calc["grand_total"],
        "html_bytes": len(doc.encode("utf-8")),
        "html": doc,
    }


def format_invoice_summary(invoice: dict[str, Any], doc_type: str = "invoice") -> dict[str, Any]:
    """Produce a compact Markdown ledger summary for an invoice or quote."""
    calc = calculate_invoice_totals(
        items=invoice.get("items", []),
        currency=str(invoice.get("currency", "USD")),
        tax_rate=invoice.get("tax_rate", 0.0),
        global_discount=invoice.get("global_discount", 0.0),
        shipping=invoice.get("shipping", 0.0),
    )
    cur = calc["currency"]
    lines = [
        f"### {doc_type.replace('_', ' ').title()} `{invoice.get('number', 'N/A')}`",
        f"- **Date:** {invoice.get('issue_date', 'TBD')} | **Due:** {invoice.get('due_date', 'TBD')}",
        f"- **Items:** {calc['item_count']} | **Subtotal:** {_money_str(_dec(calc['subtotal']), cur)}",
        f"- **Discounts:** -{_money_str(_dec(calc['discount_total']), cur)} | **Tax:** {_money_str(_dec(calc['tax_total']), cur)}",
        f"- **Grand Total:** **{calc['grand_total_formatted']}**",
    ]
    return {"grand_total": calc["grand_total"], "currency": cur, "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "calculate_invoice_totals":
        return calculate_invoice_totals(
            items=args.get("items", []),
            currency=args.get("currency", "USD"),
            tax_rate=args.get("tax_rate", 0.0),
            global_discount=args.get("global_discount", 0.0),
            shipping=args.get("shipping", 0.0),
        )
    if name == "verify_invoice_arithmetic":
        return verify_invoice_arithmetic(invoice=args.get("invoice", {}), tolerance=args.get("tolerance", 0.01))
    if name == "render_invoice_html":
        return render_invoice_html(
            invoice=args.get("invoice", {}),
            doc_type=args.get("doc_type", "invoice"),
            language=args.get("language", "bilingual"),
            accent_color=args.get("accent_color", "#163a5f"),
        )
    if name == "format_invoice_summary":
        return format_invoice_summary(invoice=args.get("invoice", {}), doc_type=args.get("doc_type", "invoice"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Print-Ready Invoice & Quote HTML Engine CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
