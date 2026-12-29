"""Tests for semver-release-plan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import semver_release_plan as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-semver-release-plan"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_parse_conventional_commits_and_breaking() -> None:
    commits = [
        "feat(api): add batch endpoint #42",
        "fix(cli): handle empty json",
        "refactor!: drop legacy flags\n\nBREAKING CHANGE: --legacy flag removed",
        "not a conventional commit",
    ]
    res = mod.parse_conventional_commits(commits)
    assert res["parsed_count"] == 3
    assert res["invalid_count"] == 1
    assert res["breaking_count"] == 1
    assert res["commits"][0]["scope"] == "api"
    assert res["commits"][0]["issues"] == ["#42"]
    assert res["commits"][2]["breaking"] is True
    assert "--legacy flag removed" in res["commits"][2]["breaking_notes"]


def test_compute_next_version_minor_patch_major() -> None:
    assert mod.compute_next_version("1.2.3", ["fix: typo"])["next_version"] == "1.2.4"
    assert mod.compute_next_version("1.2.3", ["feat(ui): dark mode"])["next_version"] == "1.3.0"
    assert mod.compute_next_version("1.2.3", ["feat!: new schema"])["next_version"] == "2.0.0"
    assert mod.compute_next_version("1.2.3", ["docs: readme"])["next_version"] == "1.2.3"


def test_compute_next_version_zero_major_and_prerelease() -> None:
    assert mod.compute_next_version("0.4.2", ["feat!: break"])["next_version"] == "0.5.0"
    assert mod.compute_next_version("0.4.2", ["feat!: break"], bump_zero_major=True)["next_version"] == "1.0.0"
    assert mod.compute_next_version("1.2.0", ["feat: x"], prerelease="alpha")["next_version"] == "1.3.0-alpha.0"
    assert mod.compute_next_version("1.3.0-alpha.0", ["fix: y"], prerelease="alpha")["next_version"] == "1.3.0-alpha.1"
    assert mod.compute_next_version("1.3.0-alpha.1", ["fix: z"], prerelease="beta")["next_version"] == "1.3.0-beta.0"
    assert mod.compute_next_version("1.3.0-beta.0", ["docs: note"])["next_version"] == "1.3.0"


def test_compare_semver_precedence() -> None:
    assert mod.compare_semver("1.0.0-alpha", "1.0.0-alpha.1") == -1
    assert mod.compare_semver("1.0.0-alpha.1", "1.0.0-beta") == -1
    assert mod.compare_semver("1.0.0-beta.2", "1.0.0-beta.11") == -1
    assert mod.compare_semver("1.0.0-rc.1", "1.0.0") == -1
    assert mod.compare_semver("1.0.0+build.1", "1.0.0+build.2") == 0


def test_evaluate_version_range_operators() -> None:
    assert mod.evaluate_version_range("^1.2.3", version="1.9.0")["satisfied"] is True
    assert mod.evaluate_version_range("^1.2.3", version="2.0.0")["satisfied"] is False
    assert mod.evaluate_version_range("^0.2.3", version="0.2.9")["satisfied"] is True
    assert mod.evaluate_version_range("^0.2.3", version="0.3.0")["satisfied"] is False
    assert mod.evaluate_version_range("~1.2.3", version="1.2.8")["satisfied"] is True
    assert mod.evaluate_version_range("~1.2.3", version="1.3.0")["satisfied"] is False
    assert mod.evaluate_version_range("1.x || >=3.0.0 <4.0.0", candidates=["0.9.0", "1.5.0", "2.1.0", "3.2.0"])["matched"] == ["1.5.0", "3.2.0"]
    assert mod.evaluate_version_range("1.0.0 - 2.0.0", version="1.5.0")["satisfied"] is True


def test_generate_release_notes_and_plan_release() -> None:
    commits = [
        "feat(core): add index #10",
        "fix(core): prevent crash",
        "perf!: rewrite storage engine\n\nBREAKING CHANGE: requires index rebuild",
    ]
    notes = mod.generate_release_notes("2.0.0", commits, previous_version="1.5.0", release_date="2026-12-26")
    assert "### Breaking Changes" in notes["markdown"]
    assert "### Features" in notes["markdown"]
    assert notes["upgrade_warnings"] == ["(core) requires index rebuild"] or notes["upgrade_warnings"] == ["requires index rebuild"]

    plan = mod.plan_release("1.5.0", commits, compat_range=">=2.0.0 <3.0.0", release_date="2026-12-26")
    assert plan["next_version"] == "2.0.0"
    assert plan["compat_check"]["satisfied"] is True


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("evaluate_version_range", {"range_expr": "*", "version": "0.0.1"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "evaluate_version_range"

    assert mod.handle_tool("compute_next_version", {"current_version": "bad", "commits": []})["ok"] is False
    assert mod.handle_tool("evaluate_version_range", {"range_expr": "^1.0.0"})["ok"] is False
    assert mod.handle_tool("nope", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_next_version", "--args", json.dumps({"current_version": "1.0.0", "commits": ["feat: hello"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["next_version"] == "1.1.0"

    assert mod.main(["--tool", "compute_next_version", "--args", "{invalid"]) == 2
