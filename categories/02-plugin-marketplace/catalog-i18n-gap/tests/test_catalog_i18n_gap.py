"""Tests for catalog-i18n-gap."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_ENTRIES = [
    {
        "slug": "good-i18n",
        "category": "插件市场与管理",
        "name_en": "Manifest Auditor",
        "name_zh": "清单审计器",
        "summary_en": "Audits plugin manifest contracts offline.",
        "summary_zh": "离线审计插件清单规范契约。",
        "intent_tags": ["manifest", "audit", "清单", "审计"],
    },
    {
        "slug": "weak-i18n",
        "category": "开发与运行时",
        "name_en": "Leak 中文 Name",
        "name_zh": "English Only",
        "summary_en": "TODO manifest description here",
        "summary_zh": "暂缺描述 {{placeholder}}",
        "intent_tags": ["only-en", "one-more"],
    },
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-catalog-i18n-gap"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_audit_plugin_i18n() -> None:
    good = handle_tool("audit_plugin_i18n", {"manifest": SAMPLE_ENTRIES[0]})
    assert good["ok"] is True
    assert good["result"]["complete"] is True
    assert good["result"]["score_pct"] == 100.0
    weak = handle_tool("audit_plugin_i18n", {"manifest": SAMPLE_ENTRIES[1]})
    assert weak["result"]["complete"] is False
    assert "has_name_zh" in weak["result"]["gaps"]
    assert "enough_zh_tags" in weak["result"]["gaps"]


def test_scan_catalog_i18n_gaps() -> None:
    res = handle_tool("scan_catalog_i18n_gaps", {"entries": SAMPLE_ENTRIES})
    assert res["ok"] is True
    assert res["result"]["summary"]["complete_count"] == 1
    assert res["result"]["summary"]["incomplete_count"] == 1
    assert res["result"]["categories"][0]["category"] == "开发与运行时"


def test_check_glossary_consistency() -> None:
    res = handle_tool(
        "check_glossary_consistency",
        {"entries": SAMPLE_ENTRIES, "glossary": {"manifest": "清单"}},
    )
    assert res["ok"] is True
    assert res["result"]["summary"]["glossary_terms_matched"] == 2
    assert res["result"]["summary"]["violation_count"] == 1
    assert res["result"]["violations"][0]["slug"] == "weak-i18n"


def test_detect_untranslated_fields() -> None:
    res = handle_tool("detect_untranslated_fields", {"entries": SAMPLE_ENTRIES})
    assert res["ok"] is True
    assert res["result"]["summary"]["finding_count"] >= 4
    issues = {f["issue"] for f in res["result"]["findings"]}
    assert {"zh_field_missing_cjk", "en_field_contains_cjk", "placeholder_token"}.issubset(issues)


def test_render_i18n_gap_report() -> None:
    res = handle_tool(
        "render_i18n_gap_report",
        {"entries": SAMPLE_ENTRIES, "glossary": {"manifest": "清单"}, "title": "Wave 24 I18n Audit"},
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 24 I18n Audit" in md
    assert "Glossary Consistency" in md


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_plugin_i18n", {})["ok"] is False
    assert handle_tool("scan_catalog_i18n_gaps", {"entries": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "audit_plugin_i18n", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["--tool", "audit_plugin_i18n", "--args", json.dumps({"manifest": SAMPLE_ENTRIES[0]})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["complete"] is True
