"""Tests for data-privacy-kit."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-data-privacy-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: data-privacy-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_data_inventory_catches_minimization_violations() -> None:
    res = handle_tool("audit_data_inventory", {
        "fields": [
            {"name": "user_email", "category": "pii", "purpose": "notifications", "retention_days": 365, "required_for_feature": True},
            {"name": "home_address", "category": "pii", "purpose": "", "retention_days": 0, "required_for_feature": False},
            {"name": "passport_number", "category": "sensitive_pii", "purpose": "kyc", "retention_days": 900, "required_for_feature": True},
        ],
        "max_retention_days": 730,
    })
    assert res["ok"] is True
    data = res["result"]
    assert data["status"] == "BLOCKED"
    assert data["personal_fields"] == 3
    assert any("home_address" in b for b in data["blockers"])
    assert any("passport_number" in w for w in data["warnings"])


def test_audit_consent_records_clean_and_stale() -> None:
    res = handle_tool("audit_consent_records", {
        "active_policy_version": "2026.2",
        "records": [
            {
                "subject_id": "u-1",
                "purpose": "marketing",
                "policy_version": "2026.2",
                "recorded_at": "2026-10-01T12:00:00Z",
                "channel": "web_banner",
                "revocable": True,
                "status": "granted",
            },
            {
                "subject_id": "u-2",
                "purpose": "marketing",
                "policy_version": "2025.1",
                "recorded_at": "2025-06-01T08:00:00Z",
                "channel": "mobile_app",
                "revocable": True,
                "status": "revoked",
            },
        ],
    })
    assert res["ok"] is True
    data = res["result"]
    assert data["status"] == "CONDITIONAL"
    assert data["valid_records"] == 2
    assert data["stale_policy_records"] == 1
    assert data["revoked_records"] == 1


def test_audit_encryption_defaults_pass_and_fail() -> None:
    bad = handle_tool("audit_encryption_defaults", {
        "stores": [{
            "name": "legacy-db",
            "at_rest_encrypted": False,
            "algorithm": "DES",
            "tls_version": "1.0",
            "key_rotation_days": 500,
            "pii_masked_in_logs": False,
        }]
    })
    assert bad["ok"] is True
    assert bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3

    good = handle_tool("audit_encryption_defaults", {
        "stores": [{
            "name": "modern-db",
            "at_rest_encrypted": True,
            "algorithm": "AES-256-GCM",
            "tls_version": "1.3",
            "key_rotation_days": 90,
            "pii_masked_in_logs": True,
        }]
    })
    assert good["ok"] is True
    assert good["result"]["status"] == "PASS"


def test_verify_deletion_pipeline_full_coverage() -> None:
    res = handle_tool("verify_deletion_pipeline", {
        "sla_days": 30,
        "stages": [
            {"name": "primary_db", "automated": True, "completion_days": 1, "emits_receipt": True, "tested_recently": True},
            {"name": "cache", "automated": True, "completion_days": 1, "emits_receipt": True, "tested_recently": True},
            {"name": "search_index", "automated": True, "completion_days": 2, "emits_receipt": True, "tested_recently": True},
            {"name": "analytics", "automated": True, "completion_days": 7, "emits_receipt": True, "tested_recently": True},
            {"name": "backups", "automated": True, "completion_days": 30, "emits_receipt": True, "tested_recently": True},
        ],
    })
    assert res["ok"] is True
    assert res["result"]["status"] == "PASS"
    assert res["result"]["coverage_pct"] == 100.0


def test_verify_deletion_pipeline_flags_missing_and_sla() -> None:
    res = handle_tool("verify_deletion_pipeline", {
        "sla_days": 30,
        "stages": [
            {"name": "primary_db", "automated": False, "completion_days": 45, "emits_receipt": False, "tested_recently": False},
        ],
    })
    assert res["ok"] is True
    assert res["result"]["status"] == "BLOCKED"
    assert res["result"]["coverage_pct"] == 20.0
    assert len(res["result"]["blockers"]) >= 4


def test_render_privacy_review_and_errors() -> None:
    rep = handle_tool("render_privacy_review", {
        "feature_name": "Account Profile",
        "fields": [{"name": "display_name", "category": "pii", "purpose": "profile", "retention_days": 365, "required_for_feature": True}],
        "consent_records": [{"subject_id": "u-1", "purpose": "profile", "policy_version": "1.0", "recorded_at": "2026-10-01", "channel": "web", "revocable": True}],
        "stores": [{"name": "profiles", "at_rest_encrypted": True, "algorithm": "AES-256-GCM", "tls_version": "1.3", "key_rotation_days": 90, "pii_masked_in_logs": True}],
        "deletion_stages": [
            {"name": s, "automated": True, "completion_days": 5, "emits_receipt": True, "tested_recently": True}
            for s in ("primary_db", "cache", "search_index", "analytics", "backups")
        ],
    })
    assert rep["ok"] is True
    assert rep["result"]["gate_status"] == "PASS"
    assert "Overall Gate: PASS" in rep["result"]["markdown"]
    assert handle_tool("invalid_tool", {})["ok"] is False
    assert handle_tool("audit_data_inventory", {"fields": []})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args_json = json.dumps({"stores": [{"name": "s1", "at_rest_encrypted": True, "tls_version": "1.3", "key_rotation_days": 30, "pii_masked_in_logs": True}]})
    assert main(["--tool", "audit_encryption_defaults", "--args", args_json]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "PASS"
    assert main(["--tool", "audit_encryption_defaults", "--args", "{bad"]) == 2
