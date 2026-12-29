"""Tests for registry-diff-sync plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import registry_diff_sync as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-registry-diff-sync"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_validate_registry_index_valid_and_invalid() -> None:
    good = {"plugins": [
        {"id": "superai-a", "slug": "a", "version": "1.0.0", "category": "工具与能力", "execution_mode": "local_bridge"},
        {"id": "superai-b", "slug": "b", "version": "2.1.0", "category": "插件市场与管理", "execution_mode": "cloud_mcp"},
    ]}
    ok = mod.validate_registry_index(good)
    assert ok["valid"] is True
    assert ok["plugin_count"] == 2
    assert ok["categories"]["工具与能力"] == 1

    bad = [
        {"id": "superai-a", "slug": "a", "version": "bad", "category": "X", "execution_mode": "ftp"},
        {"id": "superai-a", "slug": "a", "version": "1.0.0"},
    ]
    res = mod.validate_registry_index(bad)
    assert res["valid"] is False
    assert res["error_count"] >= 4


def test_detect_slug_collisions() -> None:
    res = mod.detect_slug_collisions(["my-tool", "my-tool", "my_tool", "my-toal"])
    assert res["has_collisions"] is True
    assert res["exact_duplicates"] == ["my-tool"]
    assert len(res["normalized_collisions"]) == 1
    assert any(m["distance"] == 1 for m in res["near_duplicates"])


def test_diff_registry_indexes_all_change_types() -> None:
    old = {"plugins": [
        {"id": "superai-a", "slug": "a", "version": "1.0.0", "category": "C1", "execution_mode": "local_bridge", "intent_tags": ["x"]},
        {"id": "superai-b", "slug": "b", "version": "2.0.0", "category": "C1", "execution_mode": "cloud_mcp"},
        {"id": "superai-gone", "slug": "gone", "version": "1.0.0", "category": "C2"},
    ]}
    new = {"plugins": [
        {"id": "superai-a", "slug": "a", "version": "2.0.0", "category": "C2", "execution_mode": "hybrid", "intent_tags": ["x", "y"]},
        {"id": "superai-b", "slug": "b", "version": "1.9.0", "category": "C1", "execution_mode": "cloud_mcp"},
        {"id": "superai-new", "slug": "new", "version": "1.0.0", "category": "C1"},
    ]}
    diff = mod.diff_registry_indexes(old, new)
    assert diff["added"] == ["new"]
    assert diff["removed"] == ["gone"]
    assert diff["upgraded"] == [{"slug": "a", "from": "1.0.0", "to": "2.0.0"}]
    assert diff["downgraded"] == [{"slug": "b", "from": "2.0.0", "to": "1.9.0"}]
    assert diff["category_moved"] == [{"slug": "a", "from": "C1", "to": "C2"}]
    assert diff["mode_changed"] == [{"slug": "a", "from": "local_bridge", "to": "hybrid"}]
    assert diff["tag_drift"] == [{"slug": "a", "added_tags": ["y"], "removed_tags": []}]


def test_build_registry_changelog_and_sync_plan() -> None:
    old = {"plugins": [{"id": "superai-a", "slug": "a", "version": "1.0.0", "category": "C1"}]}
    new = {"plugins": [
        {"id": "superai-a", "slug": "a", "version": "2.0.0", "category": "C1"},
        {"id": "superai-b", "slug": "b", "version": "1.0.0", "category": "C1"},
    ]}
    log = mod.build_registry_changelog(old, new, release_label="Wave 3")
    assert "## Wave 3" in log["markdown"]
    assert "### Added / 新增插件" in log["markdown"]
    assert "### Upgraded / 版本升级" in log["markdown"]

    plan = mod.compute_sync_plan(old, new)
    assert plan["operation_count"] == 2
    assert plan["requires_manual_review"] is True
    assert plan["high_risk_count"] == 1


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("detect_slug_collisions", {"slugs": ["alpha", "beta"]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "detect_slug_collisions"

    assert mod.handle_tool("validate_registry_index", {"index": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "detect_slug_collisions", "--args", json.dumps({"slugs": ["a-b", "a_b"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["has_collisions"] is True

    assert mod.main(["--tool", "detect_slug_collisions", "--args", "{bad"]) == 2


def test_validate_registry_index_plain_list_ok() -> None:
    entries = [{"id": "superai-only", "slug": "only", "version": "0.1.0", "category": "工具与能力"}]
    res = mod.validate_registry_index(entries)
    assert res["valid"] is True
    assert res["plugin_count"] == 1
