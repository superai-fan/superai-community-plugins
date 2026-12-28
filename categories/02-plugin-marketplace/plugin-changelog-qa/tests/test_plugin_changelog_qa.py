"""Tests for plugin-changelog-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_changelog_qa as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

GOOD_LOG = """# Changelog
## [2.0.0] - 2026-12-26
### Changed
- BREAKING: renamed output schema / 破坏性变更：重命名输出契约。

## [1.1.0] - 2026-12-01
### Added
- Added batch mode / 新增批处理模式。

## [1.0.0] - 2026-11-01
### Added
- Initial release / 首次发布。
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-changelog-qa"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_parse_version_sections() -> None:
    res = mod.parse_version_sections(GOOD_LOG)
    assert res["release_count"] == 3
    assert res["releases"][0]["has_breaking"] is True
    assert res["releases"][1]["has_feature"] is True


def test_verify_bump_matches_changelog() -> None:
    ok = mod.verify_bump_matches_changelog("1.1.0", "2.0.0", GOOD_LOG)
    assert ok["consistent"] is True
    assert ok["actual_bump"] == "major"

    bad = mod.verify_bump_matches_changelog("1.1.0", "1.2.0", "## [1.2.0] - 2026-12-26\n### Changed\n- BREAKING: dropped v1.\n")
    assert bad["consistent"] is False
    assert bad["expected_min_bump"] == "major"

    missing = mod.verify_bump_matches_changelog("2.0.0", "2.1.0", GOOD_LOG)
    assert missing["consistent"] is False


def test_audit_release_history() -> None:
    ok = mod.audit_release_history(GOOD_LOG, expected_versions=["1.0.0", "1.1.0", "2.0.0"])
    assert ok["valid"] is True

    bad_log = "## [1.0.0] - 2026-01-01\n## [2.0.0] - 2026-02-01\n## [2.0.0] - 2026-02-02\n"
    bad = mod.audit_release_history(bad_log, expected_versions=["1.0.0", "3.0.0"])
    assert bad["valid"] is False
    assert bad["duplicates"] == ["2.0.0"]
    assert bad["missing_expected"] == ["3.0.0"]
    assert len(bad["order_errors"]) == 1


def test_lint_bilingual_entries() -> None:
    assert mod.lint_bilingual_entries(GOOD_LOG, require_bilingual=True)["valid"] is True
    bad = "## [1.2.0]\n- TODO update later\n"
    res = mod.lint_bilingual_entries(bad, require_bilingual=True)
    assert res["valid"] is False
    kinds = {i["kind"] for i in res["issues"]}
    assert {"missing_date", "placeholder", "not_bilingual"} <= kinds


def test_render_changelog_qa_report() -> None:
    rep = mod.render_changelog_qa_report("1.1.0", "2.0.0", GOOD_LOG, require_bilingual=True)
    assert rep["passed"] is True
    assert "**`PASS`**" in rep["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("parse_version_sections", {"changelog": GOOD_LOG})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "parse_version_sections"

    assert mod.handle_tool("verify_bump_matches_changelog", {"old_version": "bad", "new_version": "1.0.0", "changelog": ""})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "verify_bump_matches_changelog", "--args", json.dumps({"old_version": "1.1.0", "new_version": "2.0.0", "changelog": GOOD_LOG})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["consistent"] is True

    assert mod.main(["--tool", "verify_bump_matches_changelog", "--args", "{bad"]) == 2
