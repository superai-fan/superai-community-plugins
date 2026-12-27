"""Tests for superai-multi-registry-hub."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import multi_registry_hub as mod  # noqa: E402


def _sample_plugins() -> list[dict]:
    return [
        {
            "id": "superai-alpha",
            "slug": "alpha",
            "name_en": "Alpha Search",
            "name_zh": "阿尔法检索",
            "version": "1.0.0",
            "category": "插件市场与管理",
            "execution_mode": "cloud_mcp",
            "compat": ["superai", "mcp"],
            "intent_tags": ["search", "检索", "index"],
            "summary_en": "Fast plugin index search helper.",
            "summary_zh": "快速插件索引检索工具。",
            "zero_trust_verified": True,
        },
        {
            "id": "superai-beta",
            "slug": "beta",
            "name_en": "Beta Rollback",
            "name_zh": "贝塔回滚",
            "version": "2.1.0",
            "category": "插件市场与管理",
            "execution_mode": "local_bridge",
            "compat": ["superai", "dsh"],
            "intent_tags": ["rollback", "snapshot", "回滚"],
            "summary_en": "Snapshot and rollback manager for plugins.",
            "summary_zh": "插件快照与原子回滚管理器。",
            "zero_trust_verified": False,
        },
    ]


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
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
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-multi-registry-hub"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True


def test_merge_dedupe_trust_vs_version() -> None:
    regs = [
        {
            "name": "official",
            "priority": 10,
            "plugins": [
                {"id": "superai-alpha", "slug": "alpha", "version": "1.0.0", "category": "插件市场与管理", "zero_trust_verified": True}
            ],
        },
        {
            "name": "community",
            "priority": 5,
            "plugins": [
                {"id": "superai-alpha", "slug": "alpha", "version": "1.5.0", "category": "插件市场与管理", "zero_trust_verified": True},
                {"id": "superai-gamma", "slug": "gamma", "version": "0.9.0-beta.2", "category": "工具与能力"},
            ],
        },
    ]
    by_trust = mod.merge_registries(regs, prefer_strategy="trust_then_version")
    assert by_trust["total_input_plugins"] == 3
    assert by_trust["total_plugins"] == 2
    assert by_trust["deduplicated_count"] == 1
    assert by_trust["conflicts"][0]["winner_source"] == "official"
    assert by_trust["conflicts"][0]["reason"] == "higher_priority"

    by_ver = mod.merge_registries(regs, prefer_strategy="version_then_trust")
    assert by_ver["conflicts"][0]["winner_source"] == "community"
    assert by_ver["conflicts"][0]["reason"] == "higher_version"


def test_semver_prerelease_precedence() -> None:
    assert mod._compare_versions("1.0.0", "1.0.0-alpha.1") == 1
    assert mod._compare_versions("1.0.0-alpha.2", "1.0.0-alpha.10") == -1
    assert mod._compare_versions("1.0.0-beta", "1.0.0-alpha.99") == 1
    assert mod._compare_versions("2.0.0+build.1", "2.0.0+build.2") == 0


def test_search_bilingual_and_filters() -> None:
    plugins = _sample_plugins()
    en_res = mod.search_plugins(plugins, query="rollback")
    assert en_res["total_matched"] == 1
    assert en_res["results"][0]["slug"] == "beta"

    zh_res = mod.search_plugins(plugins, query="检索", zero_trust_only=True)
    assert zh_res["total_matched"] == 1
    assert zh_res["results"][0]["slug"] == "alpha"

    mode_res = mod.search_plugins(plugins, execution_mode="local_bridge", compat=["dsh"])
    assert [r["slug"] for r in mode_res["results"]] == ["beta"]


def test_registry_diff() -> None:
    base = [
        {"id": "superai-a", "slug": "a", "version": "1.0.0", "summary_en": "old"},
        {"id": "superai-b", "slug": "b", "version": "2.0.0"},
        {"id": "superai-c", "slug": "c", "version": "1.0.0"},
    ]
    target = [
        {"id": "superai-a", "slug": "a", "version": "1.1.0", "summary_en": "new"},
        {"id": "superai-b", "slug": "b", "version": "1.9.0"},
        {"id": "superai-d", "slug": "d", "version": "0.1.0"},
    ]
    diff = mod.registry_diff(base, target)
    assert diff["added"] == ["superai-d"]
    assert diff["removed"] == ["superai-c"]
    assert diff["upgraded"] == [{"key": "superai-a", "from": "1.0.0", "to": "1.1.0"}]
    assert diff["downgraded"] == [{"key": "superai-b", "from": "2.0.0", "to": "1.9.0"}]


def test_handle_tool_errors_and_validation() -> None:
    bad_tool = mod.handle_tool("missing_tool", {})
    assert bad_tool["ok"] is False
    assert "Unknown tool" in bad_tool["error"]

    bad_args = mod.handle_tool("merge_registries", {"registries": "nope"})
    assert bad_args["ok"] is False

    missing_id = mod.handle_tool("merge_registries", {"registries": [{"name": "x", "plugins": [{}]}]})
    assert missing_id["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    spec_out = json.loads(capsys.readouterr().out)
    assert spec_out["plugin_id"] == "superai-multi-registry-hub"
    assert len(spec_out["tools"]) == 3

    payload = json.dumps({"plugins": _sample_plugins(), "query": "alpha"})
    assert mod.main(["--tool", "search_plugins", "--args", payload]) == 0
    run_out = json.loads(capsys.readouterr().out)
    assert run_out["ok"] is True
    assert run_out["result"]["results"][0]["id"] == "superai-alpha"

    assert mod.main(["--tool", "search_plugins", "--args", "{bad-json"]) == 1
