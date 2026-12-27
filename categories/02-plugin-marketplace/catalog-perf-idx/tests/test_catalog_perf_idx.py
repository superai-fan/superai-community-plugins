"""Tests for catalog-perf-idx."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SKEWED_SHARDS = [
    {"id": "s-1", "doc_count": 30000, "disk_pct": 84.0},
    {"id": "s-2", "doc_count": 10000, "disk_pct": 30.0},
    {"id": "s-3", "doc_count": 10000, "disk_pct": 31.0},
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-catalog-perf-idx"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_estimate_index_footprint() -> None:
    res = handle_tool("estimate_index_footprint", {"doc_count": 50000, "avg_terms_per_doc": 150, "replicas": 3})
    assert res["ok"] is True
    data = res["result"]
    assert data["estimated_vocab_size"] > 1000
    assert abs(data["total_replicated_mb"] - data["total_primary_mb"] * 3) < 0.01


def test_model_query_latency_ordering() -> None:
    res = handle_tool("model_query_latency", {"doc_count": 100000, "shard_count": 4, "cache_hit_ratio": 0.75})
    assert res["ok"] is True
    data = res["result"]
    assert data["p50_ms"] < data["p95_ms"] < data["p99_ms"]


def test_evaluate_shard_rebalance() -> None:
    skew = handle_tool("evaluate_shard_rebalance", {"shards": SKEWED_SHARDS, "max_skew_ratio": 1.35, "max_disk_pct": 80.0})
    assert skew["ok"] is True
    assert skew["result"]["needs_rebalance"] is True
    assert skew["result"]["hot_shards"] == ["s-1"]
    assert skew["result"]["recommended_action"] == "split_or_rebalance"

    even = handle_tool("evaluate_shard_rebalance", {"shards": [{"id": "a", "doc_count": 100, "disk_pct": 20}, {"id": "b", "doc_count": 105, "disk_pct": 21}]})
    assert even["result"]["needs_rebalance"] is False
    assert even["result"]["recommended_action"] == "none"


def test_recommend_shard_count() -> None:
    res = handle_tool("recommend_shard_count", {"doc_count": 80000, "max_docs_per_shard": 25000, "target_p95_ms": 60.0})
    assert res["ok"] is True
    assert res["result"]["recommended"]["shard_count"] >= 4
    assert res["result"]["recommended"]["feasible"] is True


def test_render_perf_idx_report() -> None:
    res = handle_tool("render_perf_idx_report", {"doc_count": 50000, "shard_count": 3, "shards": SKEWED_SHARDS, "title": "Wave 23 Index Perf"})
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 23 Index Perf" in md
    assert "Shard Balance" in md
    assert "split_or_rebalance" in md


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("estimate_index_footprint", {"doc_count": 10, "compression_ratio": 0.01})["ok"] is False
    assert handle_tool("evaluate_shard_rebalance", {"shards": []})["ok"] is False
    assert handle_tool("model_query_latency", {"doc_count": 10, "cache_hit_ratio": 1.5})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "model_query_latency", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["--tool", "model_query_latency", "--args", json.dumps({"doc_count": 10000})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["p95_ms"] > 0
