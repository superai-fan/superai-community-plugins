"""Tests for privacy-pii-policy plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import privacy_pii_policy as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-privacy-pii-policy"
    assert manifest["slug"] == "privacy-pii-policy"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_audit_compliant_inventory_passes() -> None:
    ds = [
        {"name": "users", "classification": "personal", "purpose": "account", "lawful_basis": "contract", "encrypted": True, "retention_days": 365, "auto_purge": True},
        {"name": "catalog", "classification": "public"},
    ]
    res = mod.audit_data_inventory(ds)
    assert res["verdict"] == "pass"
    assert res["compliance_score"] == 100


def test_audit_flags_missing_basis_sensitive_and_dpa() -> None:
    ds = [
        {
            "name": "health_notes",
            "classification": "sensitive",
            "purpose": "support",
            "lawful_basis": "",
            "encrypted": False,
            "shared_third_party": True,
            "dpa_signed": False,
            "retention_days": 0,
            "safeguards": [],
        }
    ]
    res = mod.audit_data_inventory(ds)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {
        "PRIV-MISSING-BASIS", "PRIV-UNENCRYPTED-PII", "PRIV-MISSING-DPA",
        "PRIV-SPECIAL-CAT-BASIS", "PRIV-SENSITIVE-SAFEGUARDS", "RET-INDEFINITE",
    } <= ids


def test_check_retention_schedule_excessive_and_no_purge() -> None:
    res = mod.check_retention_schedule([
        {"name": "sess", "classification": "personal", "purpose": "session", "retention_days": 180, "auto_purge": False},
    ])
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"RET-EXCESSIVE", "RET-NO-AUTO-PURGE"} <= ids


def test_check_cross_border_transfers() -> None:
    res = mod.check_cross_border_transfers([
        {"id": "t1", "from_region": "EU", "to_region": "US", "mechanism": "none", "encrypted_in_transit": False},
        {"id": "t2", "from_region": "EU", "to_region": "US", "mechanism": "scc", "tia_completed": False, "encrypted_in_transit": True},
        {"id": "t3", "from_region": "EU", "to_region": "JP", "mechanism": "adequacy", "encrypted_in_transit": True},
    ])
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"XFER-NO-MECHANISM", "XFER-MISSING-TIA", "XFER-UNENCRYPTED"} <= ids


def test_evaluate_dsr_sla() -> None:
    res = mod.evaluate_dsr_sla([
        {"id": "DSR-1", "framework": "gdpr", "days_elapsed": 10, "status": "completed"},
        {"id": "DSR-2", "framework": "gdpr", "days_elapsed": 27, "status": "open"},
        {"id": "DSR-3", "framework": "pipl", "days_elapsed": 20, "status": "open"},
    ])
    assert res["verdict"] == "fail"
    assert res["breach_count"] == 1
    assert res["at_risk_count"] == 1
    assert res["on_time_count"] == 1


def test_generate_privacy_report() -> None:
    out = mod.handle_tool("generate_privacy_report", {
        "org_name": "Acme",
        "datasets": [{"name": "logs", "classification": "personal", "purpose": "analytics", "lawful_basis": "legitimate_interests", "encrypted": True, "retention_days": 90, "auto_purge": True}],
        "dsr_requests": [{"id": "D1", "framework": "ccpa", "days_elapsed": 5, "status": "completed"}],
    })
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "# Privacy & PII Audit Report: Acme" in out["result"]["markdown"]
    assert "## DSR SLA Summary" in out["result"]["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_data_inventory", {"datasets": []})["ok"] is False
    assert mod.handle_tool("evaluate_dsr_sla", {"requests": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    ds_args = json.dumps({"requests": [{"id": "D1", "framework": "gdpr", "days_elapsed": 4, "status": "completed"}]})
    assert mod.main(["--tool", "evaluate_dsr_sla", "--args", ds_args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["verdict"] == "pass"
    assert mod.main(["--tool", "evaluate_dsr_sla", "--args", "{bad"]) == 2
