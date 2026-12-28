"""Tests for event-window-join plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import event_window_join as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert manifest["id"] == mod.PLUGIN_ID == "superai-event-window-join"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_join_streams_inner_and_left() -> None:
    left = [{"id": "l1", "key": "u1", "t_ms": 100}, {"id": "l2", "key": "u2", "t_ms": 200}]
    right = [{"id": "r1", "key": "u1", "t_ms": 300}]
    inner = mod.join_streams(left, right, join_type="inner", lower_ms=0, upper_ms=500)
    assert inner["matched_count"] == 1
    assert inner["unmatched_left_count"] == 0

    left_j = mod.join_streams(left, right, join_type="left", lower_ms=0, upper_ms=500)
    assert left_j["matched_count"] == 1
    assert left_j["unmatched_left_ids"] == ["l2"]


def test_join_streams_late_drop() -> None:
    left = [{"id": "l1", "key": "u1", "t_ms": 1000, "arrival_ms": 1000}]
    right = [{"id": "r1", "key": "u1", "t_ms": 100, "arrival_ms": 1200}]
    res = mod.join_streams(left, right, lower_ms=-1000, upper_ms=1000, watermark_lag_ms=200)
    assert res["late_dropped_count"] == 1


def test_detect_late_events() -> None:
    events = [{"id": "a", "t_ms": 1000}, {"id": "b", "t_ms": 1200}, {"id": "c", "t_ms": 400}]
    det = mod.detect_late_events(events, watermark_lag_ms=500)
    assert det["late_dropped_count"] == 1
    assert det["dropped_ids"] == ["c"]
    assert det["recommended_lag_ms"] > 500


def test_estimate_state_memory() -> None:
    mem = mod.estimate_state_memory(left_rps=100, right_rps=100, window_span_ms=5000, watermark_lag_ms=1000, avg_event_bytes=1024)
    assert mem["total_buffered_entries"] == 1200
    assert mem["estimated_memory_mb"] > 1.0


def test_sweep_watermark_tradeoff() -> None:
    events = [{"t_ms": 1000}, {"t_ms": 500}, {"t_ms": 1200}]
    sw = mod.sweep_watermark_tradeoff(events, lags_ms=[0, 600])
    assert sw["tradeoffs"][0]["late_dropped_count"] == 1
    assert sw["tradeoffs"][1]["late_dropped_count"] == 0


def test_audit_join_config() -> None:
    bad = mod.audit_join_config({})
    assert bad["verdict"] == "fail"

    good = mod.audit_join_config({"window_span_ms": 60000, "watermark_lag_ms": 1000, "join_key": "order_id"})
    assert good["verdict"] == "pass"


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("join_streams", {"left_events": [], "right_events": [], "lower_ms": 10, "upper_ms": 5})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"left_rps": 50, "right_rps": 50, "window_span_ms": 2000})
    assert mod.main(["--tool", "estimate_state_memory", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "estimate_state_memory", "--args", "{bad"]) == 2
