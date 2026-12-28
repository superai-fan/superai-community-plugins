"""Unit tests for invoice-pdf-html plugin."""

from __future__ import annotations

import json

import pytest

from src.invoice_pdf_html import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_invoice_totals,
    format_invoice_summary,
    handle_tool_call,
    main,
    render_invoice_html,
    verify_invoice_arithmetic,
)

SAMPLE_INVOICE = {
    "number": "INV-2026-042",
    "issue_date": "2026-12-26",
    "due_date": "2027-01-25",
    "currency": "USD",
    "tax_rate": 0.10,
    "shipping": 15.0,
    "seller": {"name": "Acme Cloud Inc.", "email": "billing@example.com"},
    "buyer": {"name": "Contoso Labs <Team>", "email": "ap@example.com"},
    "notes": "Payment due Net 30.",
    "items": [
        {"description": "Platform Seat", "qty": 3, "unit_price": "100.00"},
        {"description": "Onboarding", "qty": 1, "unit_price": "200.00", "discount_rate": 0.25},
    ],
}


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-invoice-pdf-html"
    assert {t["name"] for t in TOOL_SPEC} == {
        "calculate_invoice_totals",
        "verify_invoice_arithmetic",
        "render_invoice_html",
        "format_invoice_summary",
    }


def test_calculate_invoice_totals_exact_decimal() -> None:
    # Gross: 300 + 200 = 500; Line discount: 50; Net: 450; Tax 10%: 45; Shipping: 15 -> Total: 510.00
    res = calculate_invoice_totals(SAMPLE_INVOICE["items"], currency="USD", tax_rate=0.10, shipping=15.0)
    assert res["subtotal"] == "500.00"
    assert res["discount_total"] == "50.00"
    assert res["tax_total"] == "45.00"
    assert res["grand_total"] == "510.00"


def test_calculate_invoice_totals_global_discount_and_invalid() -> None:
    res = calculate_invoice_totals([{"description": "Item", "qty": 1, "unit_price": "100"}], tax_rate=0.1, global_discount=20)
    assert res["grand_total"] == "88.00"
    with pytest.raises(ValueError, match="tax_rate"):
        calculate_invoice_totals([{"description": "X", "qty": 1, "unit_price": 1}], tax_rate=1.5)


def test_verify_invoice_arithmetic_detects_mismatch() -> None:
    ok_inv = dict(SAMPLE_INVOICE, claimed_subtotal="500.00", claimed_grand_total="510.00")
    assert verify_invoice_arithmetic(ok_inv)["valid"] is True

    bad_inv = dict(SAMPLE_INVOICE, claimed_grand_total="500.00")
    res = verify_invoice_arithmetic(bad_inv)
    assert res["valid"] is False
    assert res["discrepancies"][0]["difference"] == "-10.00"


def test_render_invoice_html_zero_cdn_and_escaped() -> None:
    rendered = render_invoice_html(SAMPLE_INVOICE, doc_type="quote", language="bilingual")
    doc = rendered["html"]
    assert "<!DOCTYPE html>" in doc
    assert "@media print" in doc
    assert "https://" not in doc
    assert "<script" not in doc
    assert "Contoso Labs &lt;Team&gt;" in doc
    assert "QUOTATION / 报价单" in doc
    assert "$510.00" in doc


def test_render_invoice_invalid_language_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported language"):
        render_invoice_html(SAMPLE_INVOICE, language="fr")


def test_format_invoice_summary() -> None:
    out = format_invoice_summary(SAMPLE_INVOICE, doc_type="purchase_order")
    assert "Purchase Order" in out["markdown"]
    assert "$510.00" in out["markdown"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("calculate_invoice_totals", {"items": SAMPLE_INVOICE["items"], "tax_rate": 0.1, "shipping": 15})
    assert out["grand_total"] == "510.00"
