"""Unit tests for credit-ledger-audit."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_credit_lifecycle,
    generate_audit_summary,
    handle_tool_call,
    reconcile_account_snapshots,
    verify_double_entry_ledger,
)
from src.credit_ledger_audit import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-credit-ledger-audit"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "verify_double_entry_ledger",
        "audit_credit_lifecycle",
        "reconcile_account_snapshots",
        "generate_audit_summary",
    }


def test_verify_double_entry_balanced_and_unbalanced():
    good = [
        {
            "tx_id": "j1",
            "idempotency_key": "k1",
            "postings": [
                {"account": "cash", "debit": 100.0, "credit": 0.0},
                {"account": "deferred_revenue", "debit": 0.0, "credit": 100.0},
            ],
        }
    ]
    res_good = verify_double_entry_ledger(good)
    assert res_good["balanced"] is True
    assert res_good["findings_count"] == 0

    bad = good + [
        {
            "tx_id": "j2",
            "idempotency_key": "k1",
            "postings": [
                {"account": "deferred_revenue", "debit": 25.0, "credit": 0.0},
                {"account": "usage_revenue", "debit": 0.0, "credit": 20.0},
            ],
        }
    ]
    res_bad = verify_double_entry_ledger(bad)
    assert res_bad["balanced"] is False
    codes = {f["code"] for f in res_bad["findings"]}
    assert "unbalanced_entry" in codes
    assert "duplicate_idempotency_key" in codes


def test_audit_credit_lifecycle_clean():
    events = [
        {"tx_id": "t1", "account_id": "a1", "event_type": "grant", "amount": 100, "timestamp": "2026-12-01T00:00:00"},
        {"tx_id": "t2", "account_id": "a1", "event_type": "burn", "amount": 35.5, "timestamp": "2026-12-02T00:00:00"},
        {"tx_id": "t3", "account_id": "a1", "event_type": "refund", "amount": 5.5, "timestamp": "2026-12-03T00:00:00"},
    ]
    res = audit_credit_lifecycle(events)
    assert res["passed"] is True
    assert res["ending_balances"]["a1"] == pytest.approx(70.0)


def test_audit_catches_negative_over_refund_dupe_and_expiry():
    events = [
        {"tx_id": "t1", "account_id": "a1", "event_type": "grant", "amount": 20, "timestamp": "2026-12-01T00:00:00", "expires_at": "2026-12-05T00:00:00"},
        {"tx_id": "t1", "account_id": "a1", "event_type": "grant", "amount": 20, "timestamp": "2026-12-01T00:00:00"},
        {"tx_id": "t2", "account_id": "a1", "event_type": "burn", "amount": 30, "timestamp": "2026-12-10T00:00:00"},
        {"tx_id": "t3", "account_id": "a1", "event_type": "refund", "amount": 50, "timestamp": "2026-12-11T00:00:00"},
    ]
    res = audit_credit_lifecycle(events)
    codes = {a["code"] for a in res["anomalies"]}
    assert "duplicate_tx_id" in codes
    assert "burn_using_expired_credits" in codes
    assert "negative_balance_leak" in codes
    assert "over_refund" in codes


def test_reconcile_account_snapshots_detects_variance_and_missing():
    events = [
        {"tx_id": "e1", "account_id": "a1", "event_type": "grant", "amount": 50, "timestamp": "2026-12-01T00:00:00"},
        {"tx_id": "e2", "account_id": "a2", "event_type": "grant", "amount": 30, "timestamp": "2026-12-01T00:00:00"},
    ]
    recon = reconcile_account_snapshots(events, snapshots={"a1": 50.0, "a3": 10.0})
    assert recon["reconciled"] is False
    issues = {d["account_id"]: d["issue"] for d in recon["discrepancies"]}
    assert issues["a2"] == "missing_in_snapshot"
    assert issues["a3"] == "missing_in_ledger"


def test_reconcile_exact_match():
    events = [
        {"tx_id": "e1", "account_id": "a1", "event_type": "grant", "amount": "10.10", "timestamp": "2026-12-01T00:00:00"},
        {"tx_id": "e2", "account_id": "a1", "event_type": "burn", "amount": "0.20", "timestamp": "2026-12-02T00:00:00"},
    ]
    recon = reconcile_account_snapshots(events, snapshots={"a1": 9.9})
    assert recon["reconciled"] is True
    assert recon["matched_accounts"] == 1


def test_generate_audit_summary_and_dispatch():
    events = [
        {"tx_id": "e1", "account_id": "a1", "event_type": "grant", "amount": 100, "timestamp": "2026-12-01T00:00:00"},
        {"tx_id": "e2", "account_id": "a1", "event_type": "burn", "amount": 25, "timestamp": "2026-12-02T00:00:00"},
    ]
    journal = [
        {
            "tx_id": "j1",
            "postings": [
                {"account": "cash", "debit": 100, "credit": 0},
                {"account": "deferred", "debit": 0, "credit": 100},
            ],
        }
    ]
    summary = handle_tool_call(
        "generate_audit_summary",
        {"events": events, "snapshots": {"a1": 75.0}, "journal_entries": journal},
    )
    assert summary["integrity_score"] == 100
    assert summary["all_checks_passed"] is True


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        verify_double_entry_ledger([])
    with pytest.raises(ValueError):
        audit_credit_lifecycle([])
    with pytest.raises(ValueError):
        reconcile_account_snapshots([{"tx_id": "x", "account_id": "a", "event_type": "grant", "amount": 1}], "bad")
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
