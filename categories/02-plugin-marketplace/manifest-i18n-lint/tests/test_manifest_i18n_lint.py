"""Tests for manifest-i18n-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import manifest_i18n_lint as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

GOOD_MANIFEST = {
    "id": "superai-demo-auditor",
    "name_en": "Demo Manifest Auditor",
    "name_zh": "示例清单审计器",
    "summary_en": "Offline plugin manifest auditor for SuperAI and MCP catalogs.",
    "summary_zh": "离线插件清单审计器，面向 SuperAI 与 MCP 目录。",
    "intent_tags": ["manifest", "audit", "清单", "审计"],
}

BAD_MANIFEST = {
    "id": "superai-bad",
    "name_en": "Offline Plugin Validator",
    "name_zh": "English Only Name",
    "summary_en": "Validate json manifests via mcp.",
    "summary_zh": "Only english summary here.",
    "intent_tags": ["only-en"],
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-manifest-i18n-lint"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_check_brand_casing() -> None:
    ok = mod.check_brand_casing("Supports SuperAI, MCP, DSH, and JSON.")
    assert ok["consistent"] is True

    bad = mod.check_brand_casing("Works on superai with mcp and json.")
    assert bad["consistent"] is False
    expected = {m["expected"] for m in bad["mismatches"]}
    assert expected == {"SuperAI", "MCP", "JSON"}


def test_check_glossary_consistency() -> None:
    ok = mod.check_glossary_consistency(GOOD_MANIFEST)
    assert ok["consistent"] is True
    assert ok["checked_count"] >= 3

    bad = mod.check_glossary_consistency(BAD_MANIFEST)
    assert bad["consistent"] is False
    assert any(d["en"] == "manifest" for d in bad["drifted"])


def test_audit_manifest_i18n_good_and_bad() -> None:
    ok = mod.audit_manifest_i18n(GOOD_MANIFEST)
    assert ok["valid"] is True

    bad = mod.audit_manifest_i18n(BAD_MANIFEST)
    assert bad["valid"] is False
    kinds = {i["kind"] for i in bad["issues"]}
    assert "untranslated" in kinds
    assert "monolingual" in kinds
    assert "brand_casing" in kinds
    assert "glossary_drift" in kinds


def test_batch_audit_and_qa_sheet() -> None:
    batch = mod.batch_audit_manifests_i18n([GOOD_MANIFEST, BAD_MANIFEST])
    assert batch["total"] == 2
    assert batch["passed"] == 1
    assert batch["failed"] == 1

    sheet = mod.export_translation_qa_sheet([GOOD_MANIFEST, BAD_MANIFEST], title="Wave 8 QA")
    assert "# Wave 8 QA" in sheet["markdown"]
    assert sheet["row_count"] >= 4

    clean_sheet = mod.export_translation_qa_sheet([GOOD_MANIFEST])
    assert "No localization issues detected." in clean_sheet["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("check_brand_casing", {"text": "Clean MCP."})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "check_brand_casing"

    assert mod.handle_tool("audit_manifest_i18n", {"manifest": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_brand_casing", "--args", json.dumps({"text": "SuperAI and MCP"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["consistent"] is True

    assert mod.main(["--tool", "check_brand_casing", "--args", "{bad"]) == 2


def test_audit_manifest_flags_extreme_length_ratio() -> None:
    m = dict(GOOD_MANIFEST, summary_en="Short " * 35, summary_zh="很短的中文。")
    res = mod.audit_manifest_i18n(m)
    assert any(i["kind"] == "length_ratio" for i in res["issues"])
