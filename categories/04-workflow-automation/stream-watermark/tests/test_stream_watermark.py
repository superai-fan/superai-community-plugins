"""Tests for superai-stream-watermark."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import stream_watermark as mod  # noqa: E402


def _events() -> list[dict]:
    return [
        {"event_ts": 10, "proc_ts": 12, "key": "u1"},
        {"event_ts": 75, "proc_ts": 77, "key": "u1"},
        {"event_ts": 90, "proc_ts": 92, "key": "u2"},
        {"event_ts": 20, "proc_ts": 95, "key": "u1"},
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
    assert manifest["id"] == "superai-stream-watermark"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_sim_tumbling_windows_drops_late() -> None:
    res = mod.handle_tool("sim_tumbling_windows", {"window_sec": 60, "out_of_order_sec": 10, "allowed_lateness_sec": 5, "events": _events()})
    assert res["ok"] is True
    data = res["result"]
    assert data["late_dropped_count"] == 1
    assert data["windows_emitted"] >= 1


def test_sweep_allowed_lateness() -> None:
    res = mod.handle_tool(
        "sweep_allowed_lateness",
        {"window_sec": 60, "out_of_order_sec": 10, "events": _events(), "lateness_candidates_sec": [0, 30]},
    )
    assert res["ok"] is True
    curve = res["result"]["curve"]
    assert curve[0]["late_dropped_count"] == 1
    assert curve[1]["late_dropped_count"] == 0


def test_analyze_time_skew() -> None:
    res = mod.handle_tool("analyze_time_skew", {"events": _events()})
    assert res["ok"] is True
    assert res["result"]["max_skew_sec"] == 75.0
    assert res["result"]["future_event_count"] == 0


def test_sim_session_windows() -> None:
    events = [
        {"event_ts": 0, "key": "u1"},
        {"event_ts": 5, "key": "u1"},
        {"event_ts": 100, "key": "u1"},
        {"event_ts": 20, "key": "u2"},
    ]
    res = mod.handle_tool("sim_session_windows", {"gap_sec": 10, "events": events})
    assert res["ok"] is True
    assert res["result"]["session_count"] == 3
    assert res["result"]["max_session_events"] == 2


def test_audit_watermark_policy() -> None:
    good = mod.handle_tool("audit_watermark_policy", {"policy": {"out_of_order_sec": 15, "allowed_lateness_sec": 60, "late_side_output": True, "idle_source_timeout_sec": 120}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_watermark_policy", {"policy": {"out_of_order_sec": 0, "allowed_lateness_sec": 0, "late_side_output": False}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("sim_tumbling_windows", {"window_sec": 0, "events": _events()})["ok"] is False
    assert mod.handle_tool("sim_session_windows", {"gap_sec": 0, "events": _events()})["ok"] is False
    assert mod.handle_tool("analyze_time_skew", {"events": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-stream-watermark"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"events": _events()})
    assert mod.main(["--tool", "analyze_time_skew", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "analyze_time_skew", "--args", "{bad"]) == 2
