"""Tests for trie-prefix-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import trie_prefix_kit as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-trie-prefix-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_prefix_suggest_weighted() -> None:
    terms = [{"term": "deploy", "weight": 10}, {"term": "debug", "weight": 50}, {"term": "demo", "weight": 20}, {"term": "other", "weight": 1}]
    res = mod.prefix_suggest(terms, prefix="de", top_k=2)
    assert res["count"] == 3
    assert [s["term"] for s in res["suggestions"]] == ["debug", "demo"]


def test_scan_patterns_overlap_and_boundary() -> None:
    res = mod.scan_patterns("ushers", ["he", "she", "hers", "his"], allow_overlap=True)
    assert sorted(m["pattern"] for m in res["matches"]) == ["he", "hers", "she"]

    wb = mod.scan_patterns("cat catalog bobcat", ["cat"], word_boundary=True)
    assert wb["match_count"] == 1
    assert wb["matches"][0]["start"] == 0


def test_mask_and_highlight() -> None:
    masked = mod.mask_or_highlight("foo bar baz", ["bar"], mode="mask", mask_char="#")
    assert masked["output"] == "foo ### baz"

    hl = mod.mask_or_highlight("alpha beta", ["beta"], mode="highlight", open_tag="<", close_tag=">")
    assert hl["output"] == "alpha <beta>"


def test_trie_stats_and_lcp() -> None:
    st = mod.trie_stats(["superai-a", "superai-b", "superai-c"])
    assert st["longest_common_prefix"] == "superai-"
    assert st["term_count"] == 3
    assert st["compression_ratio"] < 0.6


def test_longest_prefix_match() -> None:
    res = mod.longest_prefix_match(["/api", "/api/v1", "/admin"], ["/api/v1/users", "/api/health", "/public"])
    matched = [r["matched_prefix"] for r in res["results"]]
    assert matched == ["/api/v1", "/api", None]


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("mask_or_highlight", {"text": "a", "patterns": ["a"], "mode": "explode"})["ok"] is False
    assert mod.handle_tool("prefix_suggest", {"terms": "bad", "prefix": "a"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("scan_patterns", {"text": "abc", "patterns": ["b"]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "scan_patterns"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"text": "hello world", "patterns": ["world"]})
    assert mod.main(["--tool", "scan_patterns", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["match_count"] == 1
