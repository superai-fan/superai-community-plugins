"""Tests for queue-little-law plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import queue_little_law as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-queue-little-law"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_littles_law_all_directions() -> None:
    assert mod.compute_littles_law(arrival_rps=10, avg_time_sec=0.5)["concurrency"] == 5.0
    assert mod.compute_littles_law(concurrency=6, avg_time_sec=0.3)["arrival_rps"] == 20.0
    assert mod.compute_littles_law(arrival_rps=4, concurrency=8)["avg_time_sec"] == 2.0


def test_analyze_mmc_queue_stable_and_saturated() -> None:
    ok = mod.analyze_mmc_queue(arrival_rps=8, service_time_sec=0.5, workers=6)
    assert ok["stable"] is True
    assert ok["utilization"] == round(4 / 6, 4)
    assert ok["avg_wait_sec"] >= 0.0

    sat = mod.analyze_mmc_queue(arrival_rps=12, service_time_sec=0.5, workers=5)
    assert sat["stable"] is False
    assert sat["status"] == "saturated"
    assert sat["min_stable_workers"] == 7


def test_size_worker_pool_meets_sla() -> None:
    sized = mod.size_worker_pool(arrival_rps=20, service_time_sec=0.25, max_p95_wait_sec=0.1, max_utilization=0.8)
    assert sized["recommended_workers"] >= 7
    assert sized["metrics"]["p95_wait_sec"] <= 0.1
    assert sized["metrics"]["utilization"] <= 0.8


def test_sweep_latency_curve() -> None:
    curve = mod.sweep_latency_curve(arrival_rps=10, service_time_sec=0.3, min_workers=3, max_workers=7, worker_cost_per_hour=0.2)
    assert len(curve["points"]) == 5
    assert curve["points"][0]["stable"] is False
    assert curve["points"][-1]["stable"] is True


def test_check_burst_saturation() -> None:
    burst = mod.check_burst_saturation(arrival_rps=10, service_time_sec=0.4, workers=6, burst_multiplier=2.0)
    assert burst["baseline"]["stable"] is True
    assert burst["survives_burst"] is False
    assert burst["extra_workers_for_burst"] >= 3


def test_error_handling_littles_law() -> None:
    assert mod.handle_tool("compute_littles_law", {"arrival_rps": 5})["ok"] is False
    assert mod.handle_tool("compute_littles_law", {"arrival_rps": 5, "concurrency": 1, "avg_time_sec": 0.2})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"arrival_rps": 4, "service_time_sec": 0.5, "workers": 4})
    assert mod.main(["--tool", "analyze_mmc_queue", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "analyze_mmc_queue", "--args", "{bad"]) == 2
