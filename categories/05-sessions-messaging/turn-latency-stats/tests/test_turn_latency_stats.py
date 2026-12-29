"""Tests for turn-latency-stats plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import turn_latency_stats as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-turn-latency-stats"
    assert manifest["slug"] == "turn-latency-stats"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_compute_turn_metrics() -> None:
    res = mod.compute_turn_metrics(
        request_start_ms=100.0,
        chunk_times_ms=[300.0, 325.0, 350.0, 375.0, 400.0],
        output_tokens=11,
    )
    assert res["ttft_ms"] == 200.0
    assert res["decode_ms"] == 100.0
    assert res["total_ms"] == 300.0
    assert res["tpot_ms"] == 10.0
    assert res["tokens_per_sec"] == 100.0
    assert res["itl"]["mean_ms"] == 25.0


def test_detect_stream_stalls_and_jitter() -> None:
    res = mod.detect_stream_stalls([100.0, 120.0, 140.0, 560.0, 580.0], stall_threshold_ms=200.0)
    assert res["stall_count"] == 1
    assert res["stalls"][0]["gap_ms"] == 420.0
    assert res["jitter_cv"] > 0.5


def test_summarize_latency_run_with_sla_breaches() -> None:
    samples = [
        {"ttft_ms": 200, "tpot_ms": 15, "total_ms": 900, "tokens_per_sec": 60.0},
        {"ttft_ms": 350, "tpot_ms": 20, "total_ms": 1200, "tokens_per_sec": 50.0},
        {"ttft_ms": 620, "tpot_ms": 40, "total_ms": 2200, "tokens_per_sec": 25.0},
    ]
    res = mod.summarize_latency_run(samples, sla={"max_ttft_ms": 500, "max_tpot_ms": 30, "min_tokens_per_sec": 30})
    assert res["sample_count"] == 3
    assert res["sla_passed"] is False
    assert res["sla_breaches"]["ttft_over_sla"] == 1
    assert res["sla_breaches"]["tpot_over_sla"] == 1
    assert res["sla_breaches"]["tps_below_sla"] == 1
    assert res["ttft"]["p50_ms"] == 350.0


def test_compare_endpoint_runs_improve_and_regress() -> None:
    base = [
        {"ttft_ms": 400, "tpot_ms": 30, "tokens_per_sec": 33.0},
        {"ttft_ms": 450, "tpot_ms": 32, "tokens_per_sec": 31.0},
    ]
    faster = [
        {"ttft_ms": 200, "tpot_ms": 16, "tokens_per_sec": 62.0},
        {"ttft_ms": 220, "tpot_ms": 18, "tokens_per_sec": 56.0},
    ]
    slower = [
        {"ttft_ms": 650, "tpot_ms": 48, "tokens_per_sec": 20.0},
        {"ttft_ms": 700, "tpot_ms": 50, "tokens_per_sec": 19.0},
    ]
    imp = mod.compare_endpoint_runs(base, faster, "v1", "v2")
    assert imp["verdict"] == "improve"
    assert imp["deltas_pct"]["tokens_per_sec_mean_pct"] > 50.0

    reg = mod.compare_endpoint_runs(base, slower, "v1", "v2-slow")
    assert reg["verdict"] == "regress"
    assert len(reg["regressions"]) == 3


def test_render_latency_report_markdown_and_json() -> None:
    summary = mod.summarize_latency_run([{"ttft_ms": 250, "tpot_ms": 20, "tokens_per_sec": 50.0}])
    md = mod.render_latency_report(summary=summary, fmt="markdown", title="Bench Run")
    assert "# Bench Run" in md["rendered"]
    assert "| TTFT (ms) |" in md["rendered"]

    comp = mod.compare_endpoint_runs(
        [{"ttft_ms": 300, "tpot_ms": 20, "tokens_per_sec": 50.0}],
        [{"ttft_ms": 200, "tpot_ms": 15, "tokens_per_sec": 65.0}],
    )
    js = mod.render_latency_report(comparison=comp, fmt="json")
    assert json.loads(js["rendered"])["data"]["verdict"] == "improve"


def test_compute_turn_metrics_single_chunk_and_default_tokens() -> None:
    single = mod.compute_turn_metrics(request_start_ms=50.0, chunk_times_ms=[230.0])
    assert single["output_tokens"] == 1
    assert single["ttft_ms"] == 180.0
    assert single["decode_ms"] == 0.0
    assert single["tpot_ms"] == 0.0
    assert single["itl"]["count"] == 0

    defaulted = mod.compute_turn_metrics(request_start_ms=0.0, chunk_times_ms=[100.0, 150.0, 200.0])
    assert defaulted["output_tokens"] == 3
    assert defaulted["tpot_ms"] == 50.0
    assert defaulted["tokens_per_sec"] == 20.0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("compute_turn_metrics", {"request_start_ms": 100, "chunk_times_ms": [50]})["ok"] is False
    assert mod.handle_tool("compute_turn_metrics", {"request_start_ms": 0, "chunk_times_ms": [200, 100]})["ok"] is False
    assert mod.handle_tool("detect_stream_stalls", {"chunk_times_ms": [100]})["ok"] is False
    assert mod.handle_tool("summarize_latency_run", {"samples": []})["ok"] is False
    assert mod.handle_tool("render_latency_report", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "compute_turn_metrics",
        "--args", json.dumps({"request_start_ms": 0, "chunk_times_ms": [150, 200, 250], "output_tokens": 3}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["ttft_ms"] == 150.0
