"""Tests for release-note-i18n plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import release_note_i18n as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

EN_NOTES = """## Features
- Added plugin manifest check in v1.2.0.
- BREAKING change: updated timeout default.

## Security
- Fix schema bypass vulnerability.
"""

ZH_NOTES_OK = """## 新功能
- 在 v1.2.0 中新增插件清单检查。
- 破坏性变更：更新默认超时配置。

## 安全修复
- 修复契约绕过漏洞。
"""

ZH_NOTES_BAD = """## 新功能
- 新增检查。
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-release-note-i18n"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_parse_release_note_sections() -> None:
    res = mod.parse_release_note_sections(EN_NOTES)
    assert res["section_count"] == 2
    assert res["total_bullets"] == 3
    assert res["versions"] == ["1.2.0"]
    assert res["breaking_count"] == 1
    assert res["security_count"] == 2


def test_check_bilingual_parity_pass_and_fail() -> None:
    ok = mod.check_bilingual_parity(EN_NOTES, ZH_NOTES_OK)
    assert ok["parity_ok"] is True
    assert ok["issue_count"] == 0

    bad = mod.check_bilingual_parity(EN_NOTES, ZH_NOTES_BAD)
    assert bad["parity_ok"] is False
    kinds = {i["kind"] for i in bad["issues"]}
    assert "section_count_mismatch" in kinds
    assert "version_missing_in_zh" in kinds
    assert "breaking_marker_mismatch" in kinds


def test_check_glossary_drift() -> None:
    ok = mod.check_glossary_drift(EN_NOTES, ZH_NOTES_OK)
    assert ok["consistent"] is True
    assert ok["checked_terms"] >= 4

    bad = mod.check_glossary_drift(EN_NOTES, ZH_NOTES_BAD)
    assert bad["consistent"] is False
    assert any(d["en"] == "manifest" for d in bad["drifted"])


def test_score_translation_parity_grades() -> None:
    high = mod.score_translation_parity(EN_NOTES, ZH_NOTES_OK)
    assert high["grade"] == "A"
    assert high["score"] == 100

    low = mod.score_translation_parity(EN_NOTES, ZH_NOTES_BAD)
    assert low["score"] < 50
    assert low["grade"] == "F"


def test_render_side_by_side_notes() -> None:
    tbl = mod.render_side_by_side_notes(EN_NOTES, ZH_NOTES_OK, style="table")
    assert "| English | 中文 |" in tbl["markdown"]
    assert tbl["aligned_sections"] == 2

    stk = mod.render_side_by_side_notes(EN_NOTES, ZH_NOTES_BAD, style="stacked")
    assert "**EN**:" in stk["markdown"]
    assert "_(缺失)_" in stk["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("parse_release_note_sections", {"markdown": EN_NOTES})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "parse_release_note_sections"

    assert mod.handle_tool("render_side_by_side_notes", {"en_markdown": "", "zh_markdown": "", "style": "csv"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_bilingual_parity", "--args", json.dumps({"en_markdown": EN_NOTES, "zh_markdown": ZH_NOTES_OK})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["parity_ok"] is True

    assert mod.main(["--tool", "check_bilingual_parity", "--args", "{bad"]) == 2
