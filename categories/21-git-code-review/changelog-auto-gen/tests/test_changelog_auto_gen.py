"""Tests for changelog-auto-gen plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import changelog_auto_gen as mod  # noqa: E402


SAMPLE_COMMITS = [
    {"sha": "abcdef1234", "message": "feat(api): add batch endpoint #42"},
    {"sha": "1122334455", "message": "fix(auth): handle expired token"},
    "perf: speed up diff parsing by 3x",
    "docs: update setup guide",
    "chore: bump dev tooling",
    "Random non-conventional note",
]


def test_parse_conventional_commits():
    res = mod.parse_conventional_commits(SAMPLE_COMMITS)
    assert res["summary"]["total"] == 6
    assert res["summary"]["conventional"] == 5
    assert res["summary"]["non_conventional"] == 1
    first = res["commits"][0]
    assert first["type"] == "feat"
    assert first["scope"] == "api"
    assert first["issues"] == ["#42"]
    assert first["sha"] == "abcdef1"


def test_semver_bump_major_minor_patch_none():
    assert mod.calculate_semver_bump("1.2.3", ["chore: cleanup"])["bump"] == "none"
    assert mod.calculate_semver_bump("1.2.3", ["fix: typo"])["next_version"] == "1.2.4"
    assert mod.calculate_semver_bump("1.2.3", ["feat: new flag"])["next_version"] == "1.3.0"
    assert mod.calculate_semver_bump("1.2.3", ["feat!: drop legacy api"])["next_version"] == "2.0.0"


def test_semver_breaking_footer_and_pre_1_0():
    breaking_body = {
        "message": "refactor(core): redesign config",
        "body": "BREAKING CHANGE: renamed key foo to bar",
    }
    res_pre = mod.calculate_semver_bump("0.4.2", [breaking_body], pre_1_0_strict=False)
    assert res_pre["bump"] == "minor"
    assert res_pre["next_version"] == "0.5.0"

    res_strict = mod.calculate_semver_bump("0.4.2", [breaking_body], pre_1_0_strict=True)
    assert res_strict["bump"] == "major"
    assert res_strict["next_version"] == "1.0.0"


def test_generate_changelog_markdown():
    commits = SAMPLE_COMMITS + [
        {"sha": "deadbeef", "message": "feat!: remove v1 route", "body": "BREAKING CHANGE: v1 route removed"}
    ]
    res = mod.generate_changelog(commits, version="2.0.0", release_date="2026-12-26")
    md = res["markdown"]
    assert "## [2.0.0] - 2026-12-26" in md
    assert "### Breaking Changes" in md
    assert "### Added" in md
    assert "### Fixed" in md
    assert "### Performance" in md
    assert "### Documentation" in md
    assert "Maintenance" not in md
    assert "v1 route removed" in md
    assert "2 feat" in res["summary"]


def test_handle_tool_errors():
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("calculate_semver_bump", {"current_version": "bad", "commits": []})["ok"] is False
    assert mod.handle_tool("parse_conventional_commits", {})["ok"] is False
    ok = mod.handle_tool("generate_changelog", {"commits": ["fix: patch"], "version": "1.0.1"})
    assert ok["ok"] is True


def test_cli_main_and_manifest(capsys):
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-changelog-auto-gen"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "calculate_semver_bump",
        "--args",
        json.dumps({"current_version": "v1.0.0", "commits": ["feat: hello"]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["next_version"] == "v1.1.0"

    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-changelog-auto-gen"
    assert manifest["category"] == "Git 与代码评审"
    assert len(manifest) == 14
