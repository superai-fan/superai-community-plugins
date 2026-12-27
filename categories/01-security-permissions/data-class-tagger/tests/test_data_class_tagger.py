"""Tests for data-class-tagger plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import data_class_tagger as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _dummy_luhn_16() -> str:
    # Build a deterministic synthetic 16-digit Luhn-valid number starting with 400000.
    partial = "400000123456789"
    total = 0
    for idx, ch in enumerate(reversed(partial)):
        d = int(ch)
        if idx % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return partial + str((10 - (total % 10)) % 10)


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-data-class-tagger"
    assert manifest["slug"] == "data-class-tagger"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_classify_schema_all_tiers() -> None:
    cols = [
        {"name": "sku"},
        {"name": "org_id"},
        {"name": "salary"},
        {"name": "email"},
        {"name": "diagnosis_code"},
        {"name": "card_number"},
    ]
    res = mod.classify_schema(cols, table_name="hr_billing")
    by_col = {c["column"]: c["tier"] for c in res["columns"]}
    assert by_col == {
        "sku": "public",
        "org_id": "internal",
        "salary": "confidential",
        "email": "pii",
        "diagnosis_code": "phi",
        "card_number": "pci",
    }
    assert res["highest_tier"] in ("phi", "pci")


def test_scan_sample_records_value_heuristics() -> None:
    records = [
        {"c1": "alice@example.org", "c2": "+1-555-0199", "c3": _dummy_luhn_16(), "c4": "J45.909", "c5": "green"},
    ]
    res = mod.scan_sample_records(records, table_name="raw_events")
    by_col = {c["column"]: c["tier"] for c in res["columns"]}
    assert by_col["c1"] == "pii"
    assert by_col["c2"] == "pii"
    assert by_col["c3"] == "pci"
    assert by_col["c4"] == "phi"
    assert by_col["c5"] == "public"


def test_recommend_controls() -> None:
    pci = mod.recommend_controls("pci")
    assert pci["controls"]["masking"] == "truncate_to_last4"
    assert pci["controls"]["max_retention_days"] == 365


def test_build_compliance_matrix() -> None:
    tables = [
        {"name": "users", "columns": [{"name": "email"}, {"name": "created_by"}]},
        {"name": "payments", "records": [{"acct": _dummy_luhn_16()}]},
    ]
    out = mod.handle_tool("build_compliance_matrix", {"tables": tables})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["table_count"] == 2
    assert "# Sensitive Data Compliance Matrix" in out["result"]["markdown"]


def test_diff_classifications() -> None:
    diff = mod.diff_classifications(
        {"email": "internal", "legacy_col": "pii"},
        {"email": "pii", "card_num": "pci"},
    )
    assert diff["has_escalation"] is True
    assert diff["escalated"][0]["field"] == "email"
    assert diff["added"][0]["field"] == "card_num"
    assert diff["removed"] == ["legacy_col"]


def test_description_escalation() -> None:
    res = mod.classify_schema([{"name": "attr_x", "description": "customer phone number"}])
    assert res["columns"][0]["tier"] == "pii"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("classify_schema", {"columns": []})["ok"] is False
    assert mod.handle_tool("recommend_controls", {"tier": "bogus"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "recommend_controls", "--args", json.dumps({"tier": "phi"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["tier"] == "phi"
    assert mod.main(["--tool", "recommend_controls", "--args", "{bad"]) == 2
