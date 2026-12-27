"""Tests for changelog-from-chat plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import changelog_from_chat as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-changelog-from-chat"
    assert manifest["slug"] == "changelog-from-chat"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_mine_changelog_items_all_categories_bilingual() -> None:
    tx = (
        "Alice: Breaking change: removed legacy v1 auth endpoint #102.\n"
        "Bob: Shipped CSV export feature for invoices.\n"
        "Carol: Fixed login timeout bug in PR #105.\n"
        "Dave: Deprecated old XML export format.\n"
        "Eve: Known issue with slow Safari rendering, workaround: reload.\n"
        "张三: 修复了移动端支付崩溃问题。\n"
    )
    res = mod.mine_changelog_items(tx)
    assert res["counts"]["breaking"] == 1
    assert res["counts"]["added"] == 1
    assert res["counts"]["fixed"] == 2
    assert res["counts"]["deprecated"] == 1
    assert res["counts"]["known_issue"] == 1


def test_deduplicate_entries() -> None:
    entries = [
        {"category": "fixed", "text": "Fixed login timeout bug", "confidence": 0.8},
        {"category": "fixed", "text": "Fixed login timeout bug!", "confidence": 0.92},
        {"category": "added", "text": "Added CSV export", "confidence": 0.85},
    ]
    res = mod.deduplicate_entries(entries, similarity_threshold=0.7)
    assert res["duplicates_removed"] == 1
    assert res["unique_count"] == 2


def test_suggest_semver_bump() -> None:
    assert mod.suggest_semver_bump([{"category": "breaking"}], "1.2.3")["next_version"] == "2.0.0"
    assert mod.suggest_semver_bump([{"category": "added"}], "1.2.3")["next_version"] == "1.3.0"
    assert mod.suggest_semver_bump([{"category": "fixed"}], "1.2.3")["next_version"] == "1.2.4"
    assert mod.suggest_semver_bump([{"category": "known_issue"}], "1.2.3")["recommended_bump"] == "none"


def test_filter_by_confidence() -> None:
    entries = [
        {"category": "breaking", "text": "a", "confidence": 0.95},
        {"category": "added", "text": "b", "confidence": 0.75},
    ]
    res = mod.filter_by_confidence(entries, min_confidence=0.85, categories=["breaking"])
    assert res["kept_count"] == 1
    assert res["entries"][0]["category"] == "breaking"


def test_render_keep_a_changelog_markdown_and_json() -> None:
    tx = "Alice: Breaking change dropped v1.\nBob: Fixed cache bug."
    md = mod.render_keep_a_changelog(version="2.0.0", release_date="2026-05-10", transcript=tx, fmt="markdown")
    assert "## [2.0.0] - 2026-05-10" in md["rendered"]
    assert "### Breaking Changes" in md["rendered"]
    assert "### Fixed" in md["rendered"]
    assert md["recommended_bump"] == "major"

    js = mod.render_keep_a_changelog(version="2.0.0", transcript=tx, fmt="json")
    assert json.loads(js["rendered"])["recommended_bump"] == "major"


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("mine_changelog_items", {"transcript": "  "})["ok"] is False
    assert mod.handle_tool("render_keep_a_changelog", {"fmt": "xml"})["ok"] is False
    assert mod.handle_tool("render_keep_a_changelog", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "mine_changelog_items",
        "--args", json.dumps({"transcript": "Dev: Fixed crash bug in parser."}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["counts"]["fixed"] == 1
