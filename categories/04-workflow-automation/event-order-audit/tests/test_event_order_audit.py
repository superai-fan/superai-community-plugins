"""Tests for superai-event-order-audit."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import event_order_audit as mod  # noqa: E402


def _sample_events() -> list[dict]:
    return [
        {"key": "a", "seq": 1, "event_ts": 100, "ingest_ts": 105, "partition": 0},
        {"key": "a", "seq": 3, "event_ts": 120, "ingest_ts": 124, "partition": 0},
        {"key": "a", "seq": 2, "event_ts": 110, "ingest_ts": 140, "partition": 0},
        {"key": "a", "seq": 3, "event_ts": 120, "ingest_ts": 145, "partition": 0},
        {"key": "b", "seq": 1, "event_ts": 130, "ingest_ts": 132, "partition": 1},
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
    assert manifest["id"] == "superai-event-order-audit"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True
    assert manifest["homepage"].startswith("https://superai.fan/plugins/")
    assert manifest["homepage"].endswith(manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_detect_ordering_issues() -> None:
    res = mod.handle_tool("detect_ordering_issues", {"events": _sample_events()})
    assert res["ok"] is True
    data = res["result"]
    assert data["inversion_count"] == 1
    assert data["duplicate_count"] == 1
    assert data["gap_count"] == 1
    assert data["timestamp_inversion_count"] == 1
    assert data["clean_order"] is False


def test_analyze_partition_skew_hot_and_even() -> None:
    hot = [{"partition": 0} for _ in range(9)] + [{"partition": 1}]
    res = mod.handle_tool("analyze_partition_skew", {"events": hot, "partition_count": 4})
    assert res["ok"] is True
    assert res["result"]["skew_severity"] == "high"
    assert res["result"]["empty_partitions"] == 2
    assert res["result"]["hot_partitions"][0]["partition"] == 0

    even = [{"partition": i % 4} for i in range(12)]
    res_even = mod.handle_tool("analyze_partition_skew", {"events": even, "partition_count": 4})
    assert res_even["ok"] is True
    assert res_even["result"]["gini_coefficient"] == 0.0
    assert res_even["result"]["skew_severity"] == "low"


def test_estimate_watermark_lag() -> None:
    res = mod.handle_tool(
        "estimate_watermark_lag",
        {"events": _sample_events(), "allowed_lateness_ms": 5.0},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["out_of_order_count"] == 2
    assert data["late_drop_count"] == 1
    assert data["max_ooo_lateness_ms"] == 10.0
    assert data["p95_ingest_lag_ms"] >= data["p50_ingest_lag_ms"]


def test_size_reorder_buffer() -> None:
    events = [
        {"key": "s", "seq": 1},
        {"key": "s", "seq": 5},
        {"key": "s", "seq": 2},
        {"key": "s", "seq": 6},
    ]
    res = mod.handle_tool("size_reorder_buffer", {"events": events, "target_ordered_rate": 0.99, "avg_event_bytes": 256})
    assert res["ok"] is True
    data = res["result"]
    assert data["max_displacement"] == 3
    assert data["recommended_buffer_slots"] >= 3
    assert data["estimated_buffer_bytes"] == data["recommended_buffer_slots"] * 256


def test_audit_stream_ordering_grades() -> None:
    bad = mod.handle_tool("audit_stream_ordering", {"events": _sample_events(), "partition_count": 4, "allowed_lateness_ms": 1.0})
    assert bad["ok"] is True
    assert bad["result"]["grade"] == "fail"
    assert bad["result"]["finding_count"] >= 3

    clean = [
        {"key": "k1", "seq": 1, "event_ts": 10, "ingest_ts": 11, "partition": 0},
        {"key": "k2", "seq": 1, "event_ts": 12, "ingest_ts": 13, "partition": 1},
    ]
    good = mod.handle_tool("audit_stream_ordering", {"events": clean, "partition_count": 2})
    assert good["ok"] is True
    assert good["result"]["grade"] == "pass"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("detect_ordering_issues", {"events": []})["ok"] is False
    assert mod.handle_tool("estimate_watermark_lag", {"events": [{"key": "x"}]})["ok"] is False
    assert mod.handle_tool("size_reorder_buffer", {"events": [{"key": "x"}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-event-order-audit"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"events": _sample_events()})
    assert mod.main(["--tool", "detect_ordering_issues", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "detect_ordering_issues", "--args", "{bad"]) == 2
