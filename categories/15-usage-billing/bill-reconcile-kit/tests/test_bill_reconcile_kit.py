"""Unit tests for bill-reconcile-kit."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_duplicate_invoice_lines,
    generate_dispute_packet,
    handle_tool_call,
    reconcile_usage_and_invoice,
    verify_credit_applications,
)
from src.bill_reconcile_kit import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-bill-reconcile-kit"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "reconcile_usage_and_invoice",
        "detect_duplicate_invoice_lines",
        "verify_credit_applications",
        "generate_dispute_packet",
    }


def test_reconcile_exact_match_and_rounding_drift():
    logs = [{"sku": "tok_in", "quantity": 1000, "unit_rate": 0.003}]
    inv = [{"sku": "tok_in", "quantity": 1000, "amount_usd": 3.02}]
    res = reconcile_usage_and_invoice(logs, inv, rounding_tolerance_usd=0.05)
    assert res["reconciled"] is True
    assert res["discrepancies"][0]["issue"] == "rounding_drift"


def test_reconcile_flags_rate_qty_and_unexplained():
    logs = [
        {"sku": "tok_in", "quantity": 1000, "unit_rate": 0.003},
        {"sku": "tok_out", "quantity": 1000, "unit_rate": 0.01},
        {"sku": "embed", "quantity": 5000, "unit_rate": 0.0001},
    ]
    inv = [
        {"sku": "tok_in", "quantity": 1000, "amount_usd": 5.0},  # rate mismatch
        {"sku": "tok_out", "quantity": 1500, "amount_usd": 15.0},  # qty mismatch
        {"sku": "mystery_fee", "quantity": 1, "amount_usd": 25.0},  # unexplained
    ]
    res = reconcile_usage_and_invoice(logs, inv)
    assert res["reconciled"] is False
    issues = {d["sku"]: d["issue"] for d in res["discrepancies"]}
    assert issues["tok_in"] == "rate_mismatch"
    assert issues["tok_out"] == "quantity_mismatch"
    assert issues["embed"] == "unbilled_usage"
    assert issues["mystery_fee"] == "unexplained_charge"


def test_reconcile_uses_contract_rates_override():
    logs = [{"sku": "tok_in", "quantity": 1000, "unit_rate": 0.005}]
    inv = [{"sku": "tok_in", "quantity": 1000, "amount_usd": 2.5}]
    res = reconcile_usage_and_invoice(logs, inv, contract_rates={"tok_in": 0.0025})
    assert res["reconciled"] is True
    assert res["net_variance_usd"] == 0.0


def test_detect_duplicate_invoice_lines():
    lines = [
        {"sku": "tok_in", "quantity": 1000, "amount_usd": 3.0, "period": "2026-12"},
        {"sku": "tok_in", "quantity": 1000, "amount_usd": 3.0, "period": "2026-12"},
        {"sku": "tok_out", "quantity": 500, "amount_usd": 7.5, "period": "2026-12"},
    ]
    res = detect_duplicate_invoice_lines(lines)
    assert res["duplicate_count"] == 1
    assert res["duplicate_overcharge_usd"] == pytest.approx(3.0)


def test_verify_credit_applications_missing_and_under_applied():
    expected = [
        {"credit_id": "promo_1", "amount_usd": 50.0},
        {"credit_id": "commit_2", "amount_usd": 100.0},
    ]
    applied = [
        {"credit_id": "commit_2", "amount_usd": 80.0},
    ]
    res = verify_credit_applications(expected, applied)
    assert res["verified"] is False
    assert res["total_credit_shortfall_usd"] == pytest.approx(70.0)


def test_generate_dispute_packet_and_dispatch():
    packet = handle_tool_call(
        "generate_dispute_packet",
        {
            "invoice_id": "INV-2026-12",
            "usage_logs": [{"sku": "tok_in", "quantity": 1000, "unit_rate": 0.003}],
            "invoice_lines": [
                {"sku": "tok_in", "quantity": 1000, "amount_usd": 3.0, "period": "2026-12"},
                {"sku": "tok_in", "quantity": 1000, "amount_usd": 3.0, "period": "2026-12"},
            ],
            "expected_credits": [{"credit_id": "c1", "amount_usd": 10.0}],
            "applied_credits": [],
        },
    )
    assert packet["invoice_id"] == "INV-2026-12"
    assert packet["dispute_required"] is True
    assert packet["total_disputed_usd"] == pytest.approx(13.0)


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        reconcile_usage_and_invoice([{"no_sku": 1}], [])
    with pytest.raises(ValueError):
        detect_duplicate_invoice_lines("bad")
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
