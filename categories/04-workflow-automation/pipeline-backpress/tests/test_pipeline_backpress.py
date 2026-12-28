"""Tests for superai-pipeline-backpress."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pipeline_backpress as mod  # noqa: E402


def _burst_trace() -> list[dict]:
    return [
        {"produced": 20, "consumed": 5},
        {"produced": 20, "consumed": 5},
        {"produced": 5, "consumed": 15},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == "superai-pipeline-backpress"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_simulate_credit_stream_policies() -> None:
    blk = mod.handle_tool("simulate_credit_stream", {"trace": _burst_trace(), "buffer_capacity": 15, "overflow_policy": "block"})
    assert blk["ok"] is True
    assert blk["result"]["total_blocked"] > 0
    assert blk["result"]["total_dropped"] == 0

    drp = mod.handle_tool("simulate_credit_stream", {"trace": _burst_trace(), "buffer_capacity": 15, "overflow_policy": "drop_newest"})
    assert drp["ok"] is True
    assert drp["result"]["total_dropped"] > 0


def test_compare_overflow_policies() -> None:
    res = mod.handle_tool("compare_overflow_policies", {"trace": _burst_trace(), "buffer_capacity": 15})
    assert res["ok"] is True
    pols = res["result"]["policies"]
    assert set(pols.keys()) == {"block", "drop_newest", "drop_oldest", "spill"}
    assert pols["spill"]["total_spilled"] > 0


def test_size_buffer_capacity() -> None:
    res = mod.handle_tool(
        "size_buffer_capacity",
        {"produce_rate": 120, "consume_rate": 80, "burst_duration_sec": 5, "item_bytes": 512, "safety_factor": 1.25},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["raw_burst_slots"] == 200.0
    assert data["recommended_slots"] == 250
    assert data["recommended_bytes"] == 250 * 512


def test_simulate_multistage_pipe_propagates_pressure() -> None:
    stages = [
        {"name": "ingest", "rate": 20, "capacity": 10},
        {"name": "transform", "rate": 5, "capacity": 10},
        {"name": "sink", "rate": 2, "capacity": 5},
    ]
    res = mod.handle_tool("simulate_multistage_pipe", {"stages": stages, "incoming_items": 40, "ticks": 6})
    assert res["ok"] is True
    data = res["result"]
    assert data["bottleneck_stage"] == "sink"
    assert data["emitted_items"] <= 12
    assert data["unadmitted_source"] > 0


def test_audit_backpressure_policy() -> None:
    good = mod.handle_tool("audit_backpressure_policy", {"policy": {"bounded_buffer": True, "overflow_policy": "block", "low_watermark_ratio": 0.3, "high_watermark_ratio": 0.8}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_backpressure_policy", {"policy": {"bounded_buffer": False, "durable_stream": True, "overflow_policy": "drop_newest", "low_watermark_ratio": 0.75, "high_watermark_ratio": 0.8}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("simulate_credit_stream", {"trace": [], "buffer_capacity": 10})["ok"] is False
    assert mod.handle_tool("simulate_credit_stream", {"trace": _burst_trace(), "buffer_capacity": 10, "overflow_policy": "bad"})["ok"] is False
    assert mod.handle_tool("size_buffer_capacity", {"produce_rate": 10, "consume_rate": 0, "burst_duration_sec": 5})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-pipeline-backpress"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"produce_rate": 100, "consume_rate": 50, "burst_duration_sec": 4})
    assert mod.main(["--tool", "size_buffer_capacity", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "size_buffer_capacity", "--args", "{bad"]) == 2
