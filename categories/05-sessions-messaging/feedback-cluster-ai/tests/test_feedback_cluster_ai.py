"""Tests for feedback-cluster-ai plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import feedback_cluster_ai as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-feedback-cluster-ai"
    assert manifest["slug"] == "feedback-cluster-ai"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_classify_sentiment_severity_bilingual() -> None:
    crit = mod.classify_sentiment_severity("Checkout page crashes with data loss!")
    assert crit["sentiment"] == "negative"
    assert crit["severity"] == "critical"

    pos = mod.classify_sentiment_severity("Love the fast new search experience, great work!")
    assert pos["sentiment"] == "positive"
    assert pos["severity"] == "low"

    zh = mod.classify_sentiment_severity("移动端登录超时报错，无法使用。")
    assert zh["sentiment"] == "negative"
    assert zh["severity"] == "high"


def test_deduplicate_feedback_collapses_near_dupes() -> None:
    items = [
        {"id": "1", "text": "Mobile login keeps timing out on WiFi"},
        {"id": "2", "text": "Mobile login keeps timing out on WiFi!"},
        {"id": "3", "text": "Export button missing on billing table"},
    ]
    res = mod.deduplicate_feedback(items, similarity_threshold=0.7)
    assert res["input_count"] == 3
    assert res["unique_count"] == 2
    assert res["duplicates_collapsed"] == 1
    assert res["items"][0]["duplicate_count"] == 2


def test_cluster_feedback_groups_and_ranks_by_impact() -> None:
    items = [
        {"id": "1", "text": "Payment checkout crashes when applying coupon"},
        {"id": "2", "text": "Checkout crashes after coupon code submit"},
        {"id": "3", "text": "Love the clean dark theme dashboard"},
    ]
    res = mod.cluster_feedback(items, similarity_threshold=0.18)
    assert res["cluster_count"] == 2
    top = res["clusters"][0]
    assert top["severity"] == "critical"
    assert top["sentiment"] == "negative"
    assert top["total_reports"] == 2


def test_detect_rising_pain_points() -> None:
    prev = [{"text": "Login error on mobile"}]
    recent = [
        {"text": "Login timeout error on mobile"},
        {"text": "Timeout error after token refresh"},
        {"text": "Timeout error on checkout api"},
    ]
    trend = mod.detect_rising_pain_points(prev, recent, top_k=3)
    terms = [p["term"] for p in trend["pain_points"]]
    assert "timeout" in terms
    assert trend["pain_points"][0]["delta"] >= 2


def test_generate_triage_digest_markdown_and_json() -> None:
    items = [
        {"id": "1", "text": "App crashes on PDF export"},
        {"id": "2", "text": "PDF export crashes mobile app"},
    ]
    md = mod.generate_triage_digest(items=items, fmt="markdown", title="Weekly Triage")
    assert "# Weekly Triage" in md["rendered"]
    assert "| CL-01 |" in md["rendered"]

    js = mod.generate_triage_digest(items=items, fmt="json")
    assert json.loads(js["rendered"])["cluster_count"] == 1


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("deduplicate_feedback", {"items": []})["ok"] is False
    assert mod.handle_tool("deduplicate_feedback", {"items": [{"text": "a"}], "similarity_threshold": 1.5})["ok"] is False
    assert mod.handle_tool("classify_sentiment_severity", {"text": "  "})["ok"] is False
    assert mod.handle_tool("generate_triage_digest", {"fmt": "xml"})["ok"] is False
    assert mod.handle_tool("generate_triage_digest", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "classify_sentiment_severity",
        "--args", json.dumps({"text": "App crash during checkout"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["severity"] == "critical"
