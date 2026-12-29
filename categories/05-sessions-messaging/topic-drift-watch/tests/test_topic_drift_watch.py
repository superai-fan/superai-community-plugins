"""Tests for topic-drift-watch plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import topic_drift_watch as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-topic-drift-watch"
    assert manifest["slug"] == "topic-drift-watch"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_monitor_topic_drift_detects_excursion_and_return() -> None:
    turns = [
        {"speaker": "Alice", "content": "Review postgres index latency for billing queries."},
        {"speaker": "Bob", "content": "Let's talk about weekend camping tents and hiking boots."},
        {"speaker": "Carol", "content": "Camping stoves and mountain trails are awesome."},
        {"speaker": "Alice", "content": "Back to postgres latency tuning and query indexes."},
    ]
    res = mod.monitor_topic_drift("Optimize postgres index latency", turns, drift_threshold=0.15)
    assert res["excursion_count"] == 1
    assert res["off_topic_count"] == 2
    assert res["return_events"] == 1
    assert res["excursions"][0]["length"] == 2
    assert "camping" in res["excursions"][0]["detour_keywords"]


def test_detect_excursions_bilingual_cjk() -> None:
    turns = [
        {"content": "优化支付网关超时与重试策略。"},
        {"content": "讨论一下周末电影推荐和爆米花口味。"},
    ]
    exc = mod.detect_excursions("支付网关超时重试", turns, drift_threshold=0.15)
    assert exc["excursion_count"] == 1
    assert exc["off_topic_count"] == 1


def test_suggest_refocus_prompt_en_and_zh() -> None:
    en = mod.suggest_refocus_prompt("Finalize API v2 schema", ["lunch", "coffee"], language="en")
    assert "lunch" in en["prompt"]
    assert "Finalize API v2 schema" in en["prompt"]

    zh = mod.suggest_refocus_prompt("完成发布检查清单", ["团建"], language="zh")
    assert "团建" in zh["prompt"]
    assert "完成发布检查清单" in zh["prompt"]


def test_compare_window_coherence() -> None:
    obj = "API rate limit configuration"
    drifted = [{"content": "Pizza toppings"}, {"content": "Soccer match highlights"}]
    focused = [{"content": "API rate limit burst"}, {"content": "Rate limit configuration headers"}]
    cmp_res = mod.compare_window_coherence(obj, drifted, focused)
    assert cmp_res["verdict"] == "more_focused"
    assert cmp_res["coherence_delta"] > 20


def test_render_drift_report_markdown_and_json() -> None:
    rep = mod.monitor_topic_drift("API latency", [{"content": "Pizza recipe"}], drift_threshold=0.2)
    md = mod.render_drift_report(rep, fmt="markdown", title="Drift Audit")
    assert "# Drift Audit" in md["rendered"]
    assert "DRIFT-01" in md["rendered"]

    js = mod.render_drift_report(rep, fmt="json")
    assert json.loads(js["rendered"])["excursion_count"] == 1


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("monitor_topic_drift", {"objective": " ", "turns": [{"content": "a"}]})["ok"] is False
    assert mod.handle_tool("monitor_topic_drift", {"objective": "goal", "turns": []})["ok"] is False
    assert mod.handle_tool("monitor_topic_drift", {"objective": "goal", "turns": [{"content": "a"}], "window_size": 0})["ok"] is False
    assert mod.handle_tool("suggest_refocus_prompt", {"objective": "goal", "language": "es"})["ok"] is False
    assert mod.handle_tool("render_drift_report", {"report": {}, "fmt": "csv"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "monitor_topic_drift",
        "--args", json.dumps({"objective": "cache tuning", "turns": [{"content": "redis cache tuning"}]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["excursion_count"] == 0
