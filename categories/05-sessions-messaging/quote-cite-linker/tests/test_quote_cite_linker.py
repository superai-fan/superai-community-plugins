"""Tests for quote-cite-linker plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import quote_cite_linker as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _sources() -> list[dict]:
    return [
        {"id": "1", "title": "Perf Report", "content": "After enabling caching, latency dropped by 40% across regional gateways.", "url": "https://example.com/perf"},
        {"id": "2", "title": "Security Brief", "content": "All API endpoints require TLS 1.3 and rotated signing keys.", "url": "https://example.com/sec"},
        {"id": "3", "title": "Unused Note", "content": "Legacy archive format scheduled for sunset next year."},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-quote-cite-linker"
    assert manifest["slug"] == "quote-cite-linker"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_verify_citations_supported_weak_and_broken() -> None:
    text = (
        "Latency dropped by 40% after caching [1]. "
        "Mars weather stayed sunny all week [2]. "
        "Extra claim references missing source [9]."
    )
    res = mod.verify_citations(text, _sources(), min_overlap=0.45)
    assert res["total_citations"] == 3
    assert res["supported_count"] == 1
    assert res["weak_support_count"] == 1
    assert res["broken_ref_count"] == 1
    assert res["broken_refs"] == ["9"]
    assert "3" in res["unused_source_ids"]


def test_match_quoted_claims_exact_fuzzy_unmatched() -> None:
    text = (
        'The doc states "latency dropped by 40% across regional gateways". '
        'Another line mentions "API endpoints require TLS 1.3 with rotated keys". '
        'Unknown quote "quantum penguins fly faster than light".'
    )
    res = mod.match_quoted_claims(text, _sources(), fuzzy_threshold=0.7)
    assert res["exact_count"] == 1
    assert res["fuzzy_count"] == 1
    assert res["unmatched_count"] == 1


def test_find_unsupported_claims() -> None:
    text = "Revenue increased by 25% last quarter. Costs dropped by 10% [1]. Enjoy your day."
    res = mod.find_unsupported_claims(text)
    assert res["total_sentences"] == 3
    assert res["unsupported_count"] == 1
    assert "25%" in res["claims"][0]["text"]


def test_renumber_citations_sequentially() -> None:
    text = "Point A [4]. Point B [2]. Repeat A [4]. Point C [9]."
    srcs = [
        {"id": "4", "title": "Four", "content": "A"},
        {"id": "2", "title": "Two", "content": "B"},
        {"id": "9", "title": "Nine", "content": "C"},
    ]
    res = mod.renumber_citations(text, sources=srcs)
    assert res["mapping"] == {"4": "1", "2": "2", "9": "3"}
    assert res["text"] == "Point A [1]. Point B [2]. Repeat A [1]. Point C [3]."
    assert [s["id"] for s in res["sources"]] == ["1", "2", "3"]


def test_build_bibliography_markdown_and_json() -> None:
    text = "See [2] and [1] for details."
    md = mod.build_bibliography(text, _sources(), fmt="markdown", title="Sources")
    assert "## Sources" in md["rendered"]
    assert md["entry_count"] == 2
    assert md["rendered"].index("[2]") < md["rendered"].index("[1]")
    assert "Unused Note" not in md["rendered"]

    js = mod.build_bibliography(text, _sources(), fmt="json")
    assert len(json.loads(js["rendered"])["entries"]) == 2


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("verify_citations", {"text": "  ", "sources": []})["ok"] is False
    assert mod.handle_tool("verify_citations", {"text": "hi", "sources": [], "min_overlap": 2.0})["ok"] is False
    assert mod.handle_tool("match_quoted_claims", {"text": " ", "sources": []})["ok"] is False
    assert mod.handle_tool("build_bibliography", {"text": "x", "sources": [], "fmt": "bib"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "renumber_citations",
        "--args", json.dumps({"text": "Alpha [5] and Beta [3] and Alpha [5]."}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["text"] == "Alpha [1] and Beta [2] and Alpha [1]."
