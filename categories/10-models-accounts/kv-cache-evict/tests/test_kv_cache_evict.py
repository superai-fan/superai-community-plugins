"""Tests for superai-kv-cache-evict."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-kv-cache-evict"
    assert manifest["slug"] == "kv-cache-evict"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/kv-cache-evict"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_generate_synthetic_trace_deterministic() -> None:
    r1 = handle_tool("generate_synthetic_trace", {"seq_len": 16, "sink_tokens": 2, "seed": 99})
    r2 = handle_tool("generate_synthetic_trace", {"seq_len": 16, "sink_tokens": 2, "seed": 99})
    assert r1["ok"] is True
    assert r1["result"]["trace"] == r2["result"]["trace"]
    assert len(r1["result"]["trace"]) == 16
    assert abs(sum(r1["result"]["trace"][-1]) - 1.0) < 1e-3


def test_simulate_sliding_window_drops_sinks() -> None:
    trace = handle_tool("generate_synthetic_trace", {"seq_len": 18, "sink_tokens": 2, "seed": 7})["result"]["trace"]
    res = handle_tool("simulate_eviction", {"trace": trace, "budget": 8, "policy": "sliding_window", "sink_tokens": 2})
    assert res["ok"] is True
    body = res["result"]
    assert body["eviction_count"] == 10
    assert 0 not in body["final_cache_positions"]
    assert body["final_cache_positions"] == list(range(10, 18))


def test_simulate_attention_sink_preserves_initial_tokens() -> None:
    trace = handle_tool("generate_synthetic_trace", {"seq_len": 18, "sink_tokens": 2, "seed": 7})["result"]["trace"]
    res = handle_tool("simulate_eviction", {"trace": trace, "budget": 8, "policy": "attention_sink", "sink_tokens": 2})
    assert res["ok"] is True
    body = res["result"]
    assert body["sink_retention_rate"] == 1.0
    assert 0 in body["final_cache_positions"] and 1 in body["final_cache_positions"]


def test_compare_policies_beats_sliding_window() -> None:
    trace = handle_tool(
        "generate_synthetic_trace",
        {"seq_len": 24, "sink_tokens": 2, "heavy_positions": [5, 10], "seed": 11},
    )["result"]["trace"]
    res = handle_tool("compare_policies", {"trace": trace, "budget": 10, "sink_tokens": 2, "recent_window": 3})
    assert res["ok"] is True
    body = res["result"]
    assert len(body["policies"]) == 3
    assert body["best_policy"] in ("heavy_hitter", "attention_sink")
    assert body["gain_over_sliding_window"] > 0.0


def test_estimate_memory_budget() -> None:
    res = handle_tool(
        "estimate_memory_budget",
        {"memory_gb": 4, "num_layers": 32, "num_kv_heads": 8, "head_dim": 128, "dtype_bytes": 2, "reserve_ratio": 0.0},
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["bytes_per_token"] == 131072
    assert body["max_tokens"] == 32768


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("simulate_eviction", {"trace": [], "budget": 4})["ok"] is False
    assert handle_tool("simulate_eviction", {"trace": [[1.0]], "budget": 0})["ok"] is False
    assert handle_tool("simulate_eviction", {"trace": [[1.0]], "budget": 2, "policy": "lru"})["ok"] is False
    assert handle_tool("estimate_memory_budget", {"memory_gb": 2, "num_layers": 1, "num_kv_heads": 1, "head_dim": 1, "dtype_bytes": 3})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "generate_synthetic_trace", "--args", json.dumps({"seq_len": 8, "seed": 1})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["seq_len"] == 8
    assert main(["--tool", "generate_synthetic_trace", "--args", "{bad"]) == 1
