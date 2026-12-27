"""Tests for escalation-path-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import escalation_path_sim as mod


def _sample_layers() -> list[dict]:
    return [
        {
            "name": "L1-Primary",
            "timeout_minutes": 15,
            "shifts": [
                {"responder": "alice", "start": "2026-12-01T00:00:00Z", "end": "2026-12-01T12:00:00Z"},
                {"responder": "bob", "start": "2026-12-01T16:00:00Z", "end": "2026-12-02T00:00:00Z"},
            ],
        },
        {
            "name": "L2-Backup",
            "timeout_minutes": 30,
            "shifts": [
                {"responder": "carol", "start": "2026-12-01T00:00:00Z", "end": "2026-12-01T14:00:00Z"},
            ],
        },
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-escalation-path-sim"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_analyze_coverage_gaps_spof_and_redundancy() -> None:
    res = mod.analyze_coverage(_sample_layers(), "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z")
    assert res["total_hours"] == 24
    assert res["gap_hour_count"] == 2  # 14:00-16:00
    assert res["redundant_hours"] == 12  # 00:00-12:00
    assert res["spof_hour_count"] == 10  # 12-14 + 16-24


def test_analyze_coverage_with_override_fills_gap() -> None:
    overrides = [{"layer": "L1-Primary", "responder": "dave", "start": "2026-12-01T14:00:00Z", "end": "2026-12-01T16:00:00Z"}]
    res = mod.analyze_coverage(_sample_layers(), "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z", overrides=overrides)
    assert res["gap_hour_count"] == 0
    assert res["coverage_pct"] == 100.0


def test_simulate_escalation_ack_and_breach() -> None:
    ok_sim = mod.simulate_escalation(_sample_layers(), "2026-12-01T08:00:00Z", ack_by="carol")
    assert ok_sim["acknowledged"] is True
    assert ok_sim["acked_layer"] == "L2-Backup"
    assert ok_sim["time_to_ack_minutes"] == 15

    breach = mod.simulate_escalation(_sample_layers(), "2026-12-01T14:30:00Z", ack_by="alice")
    assert breach["outcome"] == "unacknowledged_breach"


def test_measure_alert_fatigue_off_hours_and_unrouted() -> None:
    alerts = [
        {"id": "a1", "time": "2026-12-01T02:00:00Z"},
        {"id": "a2", "time": "2026-12-01T03:00:00Z"},
        {"id": "a3", "time": "2026-12-01T10:00:00Z"},
        {"id": "a4", "time": "2026-12-01T15:00:00Z"},  # gap
    ]
    res = mod.measure_alert_fatigue(alerts, _sample_layers(), fatigue_threshold=3)
    assert res["unrouted_alerts"] == 1
    assert res["responder_stats"]["alice"]["total_pages"] == 3
    assert res["responder_stats"]["alice"]["off_hours_pages"] == 2
    assert res["fatigued_responders"] == ["alice"]


def test_resolve_oncall_at_with_timezone_and_rotation() -> None:
    layers = [
        {
            "name": "L1-Rot",
            "timeout_minutes": 10,
            "rotation": {"members": ["u1", "u2"], "handoff_days": 7, "anchor_start": "2026-12-01T00:00:00Z"},
        }
    ]
    res = mod.resolve_oncall_at(layers, "2026-12-09T12:00:00Z", timezone_name="UTC")
    assert res["covered"] is True
    assert res["unique_responders"] == ["u2"]


def test_balance_rotation_fairness() -> None:
    res = mod.balance_rotation(["alice", "bob", "carol"], window_days=21, shift_days=7, start_date="2026-12-01")
    assert res["shift_count"] == 3
    assert list(res["hours_per_member"].values()) == [168, 168, 168]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("balance_rotation", {"members": []})["ok"] is False
    assert mod.handle_tool("analyze_coverage", {"layers": _sample_layers(), "window_start": "2026-12-02T00:00:00Z", "window_end": "2026-12-01T00:00:00Z"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"members": ["a", "b"], "window_days": 14, "shift_days": 7})
    assert mod.main(["--tool", "balance_rotation", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["shift_count"] == 2
