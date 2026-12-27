"""Unit tests for mobile-bw-budget."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    estimate_network_waterfall,
    evaluate_asset_budget,
    handle_tool_call,
    plan_payload_chunks,
    recommend_optimizations,
)
from src.mobile_bw_budget import main


def _sample_assets() -> list[dict]:
    return [
        {"name": "index.html", "type": "html", "bytes": 24_000, "compressed": False},
        {"name": "app.js", "type": "js", "bytes": 420_000, "compressed": False},
        {"name": "styles.css", "type": "css", "bytes": 38_000, "compressed": True},
        {"name": "hero.png", "type": "image", "bytes": 320_000},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mobile-bw-budget"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "evaluate_asset_budget",
        "estimate_network_waterfall",
        "recommend_optimizations",
        "plan_payload_chunks",
    }


def test_evaluate_asset_budget_over_budget() -> None:
    res = evaluate_asset_budget(_sample_assets(), network="4g_slow", budget_ms=1500)
    assert res["passed"] is False
    assert res["total_bytes"] == 802_000
    over_types = {item["type"] for item in res["over_budget_types"]}
    assert "js" in over_types
    assert "image" in over_types


def test_evaluate_asset_budget_lightweight_passes() -> None:
    light = [
        {"name": "index.html", "type": "html", "bytes": 12_000, "compressed": True},
        {"name": "app.js", "type": "js", "bytes": 65_000, "compressed": True},
    ]
    res = evaluate_asset_budget(light, network="4g_fast", budget_ms=2000)
    assert res["passed"] is True
    assert res["time_margin_ms"] > 0


def test_estimate_network_waterfall_ordering() -> None:
    wf = estimate_network_waterfall(total_bytes=500_000, request_count=10, unique_origins=2)
    assert wf["profiles"]["3g_slow"]["total_ms"] > wf["profiles"]["4g_slow"]["total_ms"]
    assert wf["profiles"]["4g_slow"]["total_ms"] > wf["profiles"]["5g_mid"]["total_ms"]


def test_recommend_optimizations_finds_compression_and_split() -> None:
    rec = recommend_optimizations(_sample_assets(), network="4g_slow")
    assert rec["total_savings_bytes"] > 200_000
    actions = {r["action"] for r in rec["recommendations"]}
    assert "enable_brotli_gzip" in actions
    assert "transcode_webp_avif" in actions
    assert "code_split_chunks" in actions


def test_plan_payload_chunks_and_validation() -> None:
    plan = plan_payload_chunks(5_000_000, network="4g_slow", max_chunk_ms=1500, concurrency=3, direction="upload")
    assert plan["recommended_chunk_bytes"] >= 16384
    assert plan["recommended_chunk_bytes"] % 16384 == 0
    assert plan["chunk_count"] > 0
    assert plan["wave_count"] >= 1

    with pytest.raises(ValueError, match="non-negative"):
        plan_payload_chunks(-10)


def test_invalid_network_profile_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported network"):
        evaluate_asset_budget(_sample_assets(), network="dialup_9600")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("estimate_network_waterfall", {"total_bytes": 100_000})
    assert "5g_mid" in res["profiles"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
    assert len(out["tools"]) == 4
