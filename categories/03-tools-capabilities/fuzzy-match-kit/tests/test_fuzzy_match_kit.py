"""Tests for fuzzy-match-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import fuzzy_match_kit as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-fuzzy-match-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compare_strings_metrics() -> None:
    res = mod.compare_strings("martha", "marhta")
    assert res["damerau_distance"] == 1
    assert res["jaro_winkler"] > 0.95
    assert res["soundex_match"] is True
    assert res["hybrid_score"] > 0.7


def test_rank_candidates_multiple_algorithms() -> None:
    cands = ["configs", "confirm", "apple", "conflict", "configuration"]
    ranked = mod.rank_candidates("config", cands, algorithm="trigram", top_k=2)
    assert ranked["matches"][0]["candidate"] == "configs"

    jw_top = mod.rank_candidates("config", cands, algorithm="jaro_winkler", top_k=2)
    assert jw_top["matches"][0]["candidate"] == "configs"

    sub = mod.rank_candidates("cfg", cands, algorithm="subsequence", min_score=0.1)
    assert any(m["candidate"] == "configuration" for m in sub["matches"])


def test_phonetic_encode_collisions() -> None:
    res = mod.phonetic_encode(["Robert", "Rupert", "Smith", "Smyth"])
    assert res["soundex_collisions"]["R163"] == ["Robert", "Rupert"]
    assert res["soundex_collisions"]["S530"] == ["Smith", "Smyth"]


def test_find_duplicate_pairs_and_clusters() -> None:
    items = ["database-service", "database-servcie", "databse-service", "auth-gateway"]
    res = mod.find_duplicate_pairs(items, threshold=0.80, algorithm="jaro_winkler")
    assert res["pair_count"] >= 2
    assert len(res["clusters"]) == 1
    assert len(res["clusters"][0]) == 3


def test_autocomplete_filter_ordering() -> None:
    entries = ["my-search-box", "search-panel", "search", "smart-check"]
    res = mod.autocomplete_filter("search", entries)
    assert res["matches"][0]["entry"] == "search"
    assert res["matches"][1]["entry"] == "search-panel"
    assert res["matches"][1]["match_type"] == "prefix"


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("rank_candidates", {"query": "a", "candidates": [], "algorithm": "bad"})["ok"] is False
    assert mod.handle_tool("find_duplicate_pairs", {"items": ["a"], "threshold": 1.5})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("compare_strings", {"a": "cat", "b": "cat"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "compare_strings"
    assert ok["result"]["exact_match"] is True


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"query": "cfg", "entries": ["config", "zebra"]})
    assert mod.main(["--tool", "autocomplete_filter", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["matches"][0]["entry"] == "config"
