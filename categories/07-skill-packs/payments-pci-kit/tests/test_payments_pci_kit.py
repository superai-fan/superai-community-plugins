"""Tests for payments-pci-kit."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-payments-pci-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: payments-pci-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_pci_tokenization() -> None:
    good = handle_tool("audit_pci_tokenization", {
        "stores_raw_pan": False,
        "stores_cvv": False,
        "uses_hosted_tokenization": True,
        "tls_min_1_2": True,
        "logs_redact_card_fields": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"
    assert good["result"]["estimated_saq_scope"] == "SAQ-A"

    bad = handle_tool("audit_pci_tokenization", {"stores_raw_pan": True, "stores_cvv": True, "tls_min_1_2": False, "logs_redact_card_fields": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 4


def test_audit_charge_and_sca() -> None:
    good = handle_tool("audit_charge_and_sca", {
        "idempotency_key_required": True,
        "server_computes_amount": True,
        "supports_3ds2_sca": True,
        "velocity_fraud_checks": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_charge_and_sca", {"idempotency_key_required": False, "server_computes_amount": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_webhook_reconciliation() -> None:
    good = handle_tool("audit_webhook_reconciliation", {
        "hmac_signature_verified": True,
        "event_id_deduplicated": True,
        "timestamp_tolerance_sec": 180,
        "daily_psp_reconciliation": True,
        "async_queue_ack_fast": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_webhook_reconciliation", {"hmac_signature_verified": False, "event_id_deduplicated": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_refunds_chargebacks() -> None:
    good = handle_tool("audit_refunds_chargebacks", {
        "prevents_over_refund": True,
        "dual_approval_high_value": True,
        "dispute_evidence_template": True,
        "chargeback_ratio_pct": 0.15,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_refunds_chargebacks", {"prevents_over_refund": False, "chargeback_ratio_pct": 1.1, "idempotent_refunds": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_render_payments_review() -> None:
    rep = handle_tool("render_payments_review", {
        "system_name": "checkout-v2",
        "pci": {"stores_raw_pan": False, "stores_cvv": False, "uses_hosted_tokenization": True, "tls_min_1_2": True, "logs_redact_card_fields": True},
        "charge": {"idempotency_key_required": True, "server_computes_amount": True, "supports_3ds2_sca": True, "velocity_fraud_checks": True},
        "webhook": {"hmac_signature_verified": True, "event_id_deduplicated": True, "daily_psp_reconciliation": True},
        "disputes": {"prevents_over_refund": True, "dual_approval_high_value": True, "dispute_evidence_template": True, "chargeback_ratio_pct": 0.1},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_refunds_chargebacks", {"chargeback_ratio_pct": -0.5})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"stores_raw_pan": False, "stores_cvv": False, "uses_hosted_tokenization": True, "tls_min_1_2": True, "logs_redact_card_fields": True})
    assert main(["--tool", "audit_pci_tokenization", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "audit_pci_tokenization", "--args", "{bad"]) == 2
