"""Tests for kv-prefix-planner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import kv_prefix_planner as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-kv-prefix-planner"
    assert manifest["slug"] == "kv-prefix-planner"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/kv-prefix-planner"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_analyze_prefix_reuse_shared_system() -> None:
    shared = "You are a concise technical assistant that always answers in structured bullet points. "
    prompts = [shared + "Explain caching.", shared + "Explain sharding.", shared + "Explain indexing."]
    res = mod.analyze_prefix_reuse(prompts, min_cache_tokens=5)
    assert res["cache_eligible"] is True
    assert res["prefix_tokens"] >= 5
    assert res["cache_hit_byte_ratio"] > 0.5
    assert res["cache_hit_token_ratio"] > 0.5
    assert len(res["suffix_tokens"]) == 3


def test_detect_cache_breakers_identifies_volatile_tokens() -> None:
    text = (
        "Timestamp: 2026-12-26T10:30:00Z trace_abcdef123456 "
        "id=123e4567-e89b-12d3-a456-426614174000 " + ("stable instructions " * 30)
    )
    res = mod.detect_cache_breakers(text)
    kinds = {f["kind"] for f in res["findings"]}
    assert "iso_timestamp" in kinds
    assert "uuid" in kinds
    assert "hex_id" in kinds
    assert res["cache_safe_prefix"] is False


def test_optimize_block_order_moves_volatile_last() -> None:
    blocks = [
        {"id": "clock", "content": "Current time is 2026-12-26T10:00:00Z", "tokens": 10},
        {"id": "sys", "content": "Always verify sources before answering.", "tokens": 40, "stable": True},
        {"id": "tools", "content": "Tool docs for search and summarize.", "tokens": 60, "stable": True},
    ]
    res = mod.optimize_block_order(blocks, min_cache_tokens=20)
    assert res["ordered_ids"] == ["sys", "tools", "clock"]
    assert res["stable_prefix_tokens"] == 100
    assert res["recommended_breakpoint_index"] == 1
    assert res["cache_eligible"] is True


def test_estimate_cache_savings_positive_and_inactive() -> None:
    sav = mod.estimate_cache_savings(prefix_tokens=2000, suffix_tokens=200, num_requests=20, input_cost_per_1m=3.0)
    assert sav["cache_activated"] is True
    assert sav["savings_usd"] > 0
    assert sav["savings_pct"] > 70.0

    inactive = mod.estimate_cache_savings(prefix_tokens=5, suffix_tokens=200, num_requests=10, min_cache_tokens=16)
    assert inactive["cache_activated"] is False
    assert inactive["savings_usd"] == 0.0


def test_segment_messages_splits_prefix_and_tail() -> None:
    msgs = [
        {"role": "system", "content": "You are a reliable offline assistant. Follow all rules strictly."},
        {"role": "user", "content": "What is my status?"},
        {"role": "assistant", "content": "All systems nominal."},
    ]
    res = mod.segment_messages(msgs, min_cache_tokens=5)
    assert res["prefix_count"] == 1
    assert res["tail_count"] == 2
    assert res["cache_eligible"] is True
    assert res["prefix_ratio"] > 0.3


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("detect_cache_breakers", {"text": "Clean stable rules."})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["result"]["cache_safe_prefix"] is True

    assert mod.handle_tool("analyze_prefix_reuse", {"prompts": ["only one"]})["ok"] is False
    assert mod.handle_tool("estimate_cache_savings", {"prefix_tokens": 10, "suffix_tokens": 5, "num_requests": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"prefix_tokens": 1000, "suffix_tokens": 100, "num_requests": 10})
    assert mod.main(["--tool", "estimate_cache_savings", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["cache_activated"] is True
