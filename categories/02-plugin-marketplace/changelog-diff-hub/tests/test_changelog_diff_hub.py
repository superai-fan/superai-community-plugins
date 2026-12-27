"""Tests for changelog-diff-hub plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import changelog_diff_hub as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

LOG_A = """# Changelog
## [Unreleased]
### Added
- Upcoming batch mode.

## [2.0.0] - 2026-12-20
### Changed
- BREAKING: renamed output field to payload.
### Security
- Fix header injection vulnerability.

## [1.0.0] - 2026-11-01
### Added
- Initial release.
"""

LOG_B = """# Changelog
## [1.2.0] - 2026-12-18
### Removed
- Drop legacy v1 endpoint.
### Fixed
- Handle empty input cleanly.
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-changelog-diff-hub"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_parse_keepachangelog() -> None:
    res = mod.parse_keepachangelog(LOG_A, plugin_name="alpha")
    assert res["plugin"] == "alpha"
    assert res["release_count"] == 3
    assert res["total_items"] == 4
    assert res["unknown_sections"] == []


def test_filter_changelog_entries() -> None:
    res = mod.filter_changelog_entries(
        {"alpha": LOG_A, "beta": LOG_B},
        since="2026-12-01",
        until="2026-12-31",
        sections=["Security", "Fixed"],
    )
    assert res["matched_count"] == 2
    assert {e["plugin"] for e in res["entries"]} == {"alpha", "beta"}


def test_extract_breaking_and_security() -> None:
    res = mod.extract_breaking_and_security({"alpha": LOG_A, "beta": LOG_B})
    assert res["urgency"] == "critical"
    assert res["security_count"] == 1
    assert res["breaking_count"] == 2


def test_merge_release_bulletin() -> None:
    res = mod.merge_release_bulletin({"alpha": LOG_A, "beta": LOG_B}, title="December Bulletin", since="2026-12-01")
    assert "# December Bulletin" in res["markdown"]
    assert "## Security / 安全修复" in res["markdown"]
    assert "## Removed / 已移除" in res["markdown"]
    assert res["entry_count"] == 4


def test_lint_changelog_format_valid_and_invalid() -> None:
    ok = mod.lint_changelog_format(LOG_A)
    assert ok["valid"] is True
    assert ok["error_count"] == 0

    bad = "# Changelog\n## [badver]\n### Misc\n- item\n## [badver]\n"
    res = mod.lint_changelog_format(bad)
    assert res["valid"] is False
    assert res["error_count"] >= 2
    assert any("Non-standard section" in w for w in res["warnings"])


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("parse_keepachangelog", {"markdown": LOG_B})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "parse_keepachangelog"

    assert mod.handle_tool("filter_changelog_entries", {"changelogs": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "lint_changelog_format", "--args", json.dumps({"markdown": LOG_B})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["valid"] is True

    assert mod.main(["--tool", "lint_changelog_format", "--args", "{bad"]) == 2
