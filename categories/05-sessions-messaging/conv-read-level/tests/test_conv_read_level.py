"""Tests for conv-read-level plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import conv_read_level as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-conv-read-level"
    assert manifest["slug"] == "conv-read-level"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_analyze_readability_simple_vs_dense() -> None:
    simple = mod.analyze_readability("Open Settings. Click Save. Your changes take effect now.")
    dense = mod.analyze_readability(
        "Prior to commencing deployment, the API and SLA configurations must be utilized to leverage "
        "synergy across KPIs, which was reviewed by the team."
    )
    assert simple["reading_ease"] > dense["reading_ease"]
    assert dense["cognitive_load_score"] > simple["cognitive_load_score"]
    assert "synergy" in dense["jargon_hits"]
    assert "API" in dense["acronyms"]
    assert dense["passive_count"] >= 1


def test_analyze_readability_zh() -> None:
    res = mod.analyze_readability("我们需要赋能团队并拉通抓手，确保闭环落地，同时提升颗粒度。")
    assert res["language"] == "zh"
    assert len(res["jargon_hits"]) >= 3


def test_suggest_plain_rewrites_improves_ease() -> None:
    draft = "In order to commence deployment, please utilize this guide to leverage synergy approximately soon."
    rw = mod.suggest_plain_rewrites(draft)
    assert rw["swap_count"] >= 4
    assert "utilize" not in rw["rewritten"].lower()
    assert "synergy" not in rw["rewritten"].lower()
    assert rw["ease_delta"] > 0


def test_compare_turn_readability() -> None:
    turns = [
        "Click save to apply changes.",
        "The holistic paradigm leverage was implemented across multiple interdependent APIs, SLA gates, and SLO windows.",
    ]
    cmp_res = mod.compare_turn_readability(turns)
    assert cmp_res["easiest_turn_index"] == 0
    assert cmp_res["densest_turn_index"] == 1


def test_flag_dense_sentences() -> None:
    text = (
        "Short line. "
        "This sentence has many words, nested clauses, extra phrases, long explanations, "
        "multiple conditions, and far too many details to read quickly in chat."
    )
    flagged = mod.flag_dense_sentences(text, max_words=18, max_clauses=3)
    assert flagged["sentence_count"] == 2
    assert flagged["flagged_count"] == 1
    assert flagged["sentences"][0]["sentence_index"] == 2


def test_render_readability_report_markdown_and_json() -> None:
    analysis = mod.analyze_readability("We leverage synergy across APIs.")
    md = mod.render_readability_report(analysis, fmt="markdown", title="Readability Check")
    assert "# Readability Check" in md["rendered"]
    assert "synergy" in md["rendered"]

    js = mod.render_readability_report(analysis, fmt="json")
    assert json.loads(js["rendered"])["language"] == "en"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("analyze_readability", {"text": "  "})["ok"] is False
    assert mod.handle_tool("flag_dense_sentences", {"text": "hi", "max_words": 2})["ok"] is False
    assert mod.handle_tool("render_readability_report", {"analysis": {}, "fmt": "csv"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "suggest_plain_rewrites",
        "--args", json.dumps({"text": "In order to utilize this, start now."}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "use" in out["result"]["rewritten"].lower()
