"""Tests for batch-window-pack plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import batch_window_pack as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-batch-window-pack"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_assign_windows_tumbling_and_session() -> None:
    events = [0, 200, 1200, 1300, 5000]
    tumb = mod.assign_windows(events, window_type="tumbling", window_ms=1000)
    assert tumb["window_count"] == 3
    assert [w["event_count"] for w in tumb["windows"]] == [2, 2, 1]

    sess = mod.assign_windows(events, window_type="session", gap_ms=500)
    assert sess["window_count"] == 3


def test_assign_windows_sliding() -> None:
    events = [{"t_ms": 100, "bytes": 50}, {"t_ms": 600, "bytes": 50}]
    sl = mod.assign_windows(events, window_type="sliding", window_ms=1000, slide_ms=500)
    assert sl["window_count"] >= 2
    assert sl["max_window_events"] == 2


def test_pack_micro_batches_triggers() -> None:
    events = [
        {"id": "a", "t_ms": 0, "bytes": 300},
        {"id": "b", "t_ms": 50, "bytes": 300},
        {"id": "c", "t_ms": 100, "bytes": 600},
        {"id": "d", "t_ms": 1000, "bytes": 100},
    ]
    res = mod.pack_micro_batches(events, max_count=5, max_bytes=1000, max_wait_ms=300)
    assert res["batch_count"] == 3
    triggers = [b["trigger"] for b in res["batches"]]
    assert "max_bytes" in triggers
    assert "max_wait" in triggers


def test_compute_flush_stats() -> None:
    events = [{"t_ms": i * 50, "bytes": 200} for i in range(20)]
    stats = mod.compute_flush_stats(events, max_count=5, max_bytes=4096, max_wait_ms=1000)
    assert stats["batch_count"] == 4
    assert stats["rpc_reduction_pct"] == 80.0
    assert stats["wait_p95_ms"] >= stats["wait_p50_ms"]


def test_simulate_rate_smoothing() -> None:
    events = [{"t_ms": i * 20, "bytes": 100} for i in range(10)]
    sm = mod.simulate_rate_smoothing(events, max_count=5, max_bytes=4096, max_wait_ms=500, bucket_ms=1000)
    assert sm["peak_arrival_per_bucket"] == 10
    assert sm["peak_flush_ops_per_bucket"] == 2
    assert sm["peak_ops_reduction_pct"] == 80.0


def test_recommend_batch_config() -> None:
    rec = mod.recommend_batch_config(arrival_rps=100, avg_bytes=512, max_latency_ms=200)
    assert rec["recommended_max_wait_ms"] == 160.0
    assert rec["recommended_max_count"] >= 16
    assert rec["recommended_max_bytes"] >= 512


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("assign_windows", {"events": [], "window_type": "tumbling"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"arrival_rps": 50, "avg_bytes": 256, "max_latency_ms": 100})
    assert mod.main(["--tool", "recommend_batch_config", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "pack_micro_batches", "--args", "{bad"]) == 2
