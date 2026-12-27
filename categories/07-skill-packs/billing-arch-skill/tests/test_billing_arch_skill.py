"""Tests for billing-arch-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-billing-arch-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: billing-arch-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_verify_double_entry_ledger_balanced_and_faulty() -> None:
    good = handle_tool("verify_double_entry_ledger", {
        "entries": [{
            "idempotency_key": "j-1",
            "lines": [
                {"account": "ar", "side": "debit", "amount_minor": 2500},
                {"account": "revenue", "side": "credit", "amount_minor": 2500},
            ],
        }]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"
    assert good["result"]["net_imbalance"] == 0

    bad = handle_tool("verify_double_entry_ledger", {
        "entries": [
            {"idempotency_key": "dup", "lines": [{"account": "a", "side": "debit", "amount_minor": 100}, {"account": "b", "side": "credit", "amount_minor": 90}]},
            {"idempotency_key": "dup", "lines": [{"account": "a", "side": "debit", "amount_minor": 1.5}, {"account": "b", "side": "credit", "amount_minor": 100}]},
        ]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) >= 3


def test_audit_usage_metering() -> None:
    good = handle_tool("audit_usage_metering", {
        "meters": [{"name": "api_calls", "aggregation": "sum", "idempotency_key_enforced": True, "utc_period_boundaries": True, "late_event_grace_hours": 4, "integer_minor_units": True}]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_usage_metering", {
        "meters": [{"name": "gpu_sec", "aggregation": "avg", "idempotency_key_enforced": False, "integer_minor_units": False}]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_compute_proration_check() -> None:
    up = handle_tool("compute_proration_check", {"old_plan_cents": 2000, "new_plan_cents": 5000, "days_remaining": 15, "days_in_cycle": 30})
    assert up["ok"] is True
    assert up["result"]["unused_credit_cents"] == 1000
    assert up["result"]["new_charge_cents"] == 2500
    assert up["result"]["net_amount_due_cents"] == 1500
    assert up["result"]["direction"] == "upgrade"

    down = handle_tool("compute_proration_check", {"old_plan_cents": 5000, "new_plan_cents": 2000, "days_remaining": 15, "days_in_cycle": 30})
    assert down["ok"] is True and down["result"]["direction"] == "downgrade_credit"


def test_audit_tax_and_reconciliation() -> None:
    good = handle_tool("audit_tax_and_reconciliation", {
        "tax_hook_configured": True,
        "immutable_invoice_snapshots": True,
        "append_only_reversals": True,
        "automated_daily_reconciliation": True,
        "discrepancy_sla_hours": 24,
        "stores_minor_units_int": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_tax_and_reconciliation", {"stores_minor_units_int": False, "immutable_invoice_snapshots": False, "append_only_reversals": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_render_billing_review() -> None:
    rep = handle_tool("render_billing_review", {
        "system_name": "cloud-billing",
        "entries": [{"idempotency_key": "k1", "lines": [{"account": "ar", "side": "debit", "amount_minor": 100}, {"account": "rev", "side": "credit", "amount_minor": 100}]}],
        "meters": [{"name": "seats", "aggregation": "max", "idempotency_key_enforced": True, "utc_period_boundaries": True, "late_event_grace_hours": 2, "integer_minor_units": True}],
        "controls": {"tax_hook_configured": True, "immutable_invoice_snapshots": True, "append_only_reversals": True, "automated_daily_reconciliation": True, "discrepancy_sla_hours": 12, "stores_minor_units_int": True},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("compute_proration_check", {"old_plan_cents": 10.5, "new_plan_cents": 20, "days_remaining": 5, "days_in_cycle": 30})["ok"] is False
    assert handle_tool("verify_double_entry_ledger", {"entries": []})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"old_plan_cents": 1000, "new_plan_cents": 3000, "days_remaining": 10, "days_in_cycle": 20})
    assert main(["--tool", "compute_proration_check", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["net_amount_due_cents"] == 1000
    assert main(["--tool", "compute_proration_check", "--args", "{bad"]) == 2
