"""Tests for cache-hit-analyzer plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import cache_hit_analyzer as mod  # noqa: E402


def test_analyze_cache_hits_and_roi() -> None:
    events = [
        {"model": "m1", "prompt_tokens": 10000, "cached_tokens": 0, "cache_write_tokens": 10000},
        {"model": "m1", "prompt_tokens": 10000, "cached_tokens": 10000, "cache_write_tokens": 0},
        {"model": "m1", "prompt_tokens": 10000, "cached_tokens": 9000, "cache_write_tokens": 0},
        {"model": "m2", "prompt_tokens": 10000, "cached_tokens": 5000, "cache_write_tokens": 0},
    ]
    res = mod.handle_tool("analyze_cache_hits", {"events": events, "input_per_1m": 3.0})
    assert res["ok"] is True
    data = res["result"]
    assert data["hit_rate"] == 0.6
    assert data["classification"] == {"full_hits": 2, "partial_hits": 1, "misses": 1}
    assert data["roi"]["net_savings_usd"] > 0
    assert len(data["by_model"]) == 2


def test_diagnose_volatile_timestamp_uuid_and_req_id() -> None:
    prompts = [
        "req_abc12345 2026-01-01T10:00:00Z id=550e8400-e29b-41d4-a716-446655440000 static rules",
        "req_xyz67890 2026-01-01T10:05:00Z id=123e4567-e89b-12d3-a456-426614174000 static rules",
    ]
    res = mod.handle_tool("diagnose_miss_causes", {"prompts": prompts})
    assert res["ok"] is True
    causes = {f["cause"] for f in res["result"]["findings"]}
    assert "iso_timestamp" in causes
    assert "uuid" in causes
    assert "request_or_trace_id" in causes
    assert res["result"]["pairwise_divergences"][0]["divergence_index"] == 4


def test_diagnose_json_key_order_drift() -> None:
    prompts = [
        '{"system":"rules","version":"1","tools":["a"]}',
        '{"version":"1","system":"rules","tools":["a"]}',
    ]
    res = mod.handle_tool("diagnose_miss_causes", {"prompts": prompts})
    assert res["ok"] is True
    causes = {f["cause"] for f in res["result"]["findings"]}
    assert "json_key_order_drift" in causes


def test_recommend_cache_ttl_picks_optimal() -> None:
    gaps = [120, 600, 1200, 1800, 1500, 900, 300]
    res = mod.handle_tool("recommend_cache_ttl", {"idle_gaps_seconds": gaps, "avg_prefix_tokens": 5000})
    assert res["ok"] is True
    assert res["result"]["recommended_tier"] in {"15m", "1h"}
    assert res["result"]["recommended_ttl_seconds"] >= 900


def test_edge_cases_and_errors() -> None:
    assert mod.handle_tool("analyze_cache_hits", {"events": []})["ok"] is True
    assert mod.handle_tool("diagnose_miss_causes", {"prompts": []})["ok"] is True
    assert mod.handle_tool("recommend_cache_ttl", {"idle_gaps_seconds": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-cache-hit-analyzer"
    assert len(listed["tools"]) == 3

    rc = mod.main(["--tool", "diagnose_miss_causes", "--args", json.dumps({"prompts": ["abc", "abd"]})])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["common_prefix_chars"] == 2


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-cache-hit-analyzer"
    assert manifest["category"] == "用量与计费"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://superai.fan/plugins/cache-hit-analyzer"
    assert len(manifest) == 14
