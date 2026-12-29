"""Tests for team-shift-swap plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import team_shift_swap as mod


def _shifts() -> list[dict]:
    return [
        {"id": "s1", "responder": "alice", "start": "2026-12-01T09:00:00Z", "end": "2026-12-01T17:00:00Z"},
        {"id": "s2", "responder": "bob", "start": "2026-12-02T09:00:00Z", "end": "2026-12-02T17:00:00Z"},
        {"id": "s3", "responder": "carol", "start": "2026-12-05T09:00:00Z", "end": "2026-12-05T17:00:00Z"},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-team-shift-swap"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_schedule_fairness_clean_and_rest_violation() -> None:
    assert mod.validate_schedule_fairness(_shifts())["valid"] is True

    bad = [
        {"id": "a", "responder": "alice", "start": "2026-12-01T09:00:00Z", "end": "2026-12-01T17:00:00Z"},
        {"id": "b", "responder": "alice", "start": "2026-12-01T20:00:00Z", "end": "2026-12-02T04:00:00Z"},
    ]
    res = mod.validate_schedule_fairness(bad, min_rest_hours=11.0)
    assert res["valid"] is False
    assert res["violations"][0]["code"] == "INSUFFICIENT_REST"


def test_validate_shift_swap_approved_and_pto_blocked() -> None:
    ok = mod.validate_shift_swap(_shifts(), "s1", "s3")
    assert ok["approved"] is True

    pto = {"bob": [{"start": "2026-12-01T00:00:00Z", "end": "2026-12-01T23:59:00Z"}]}
    blocked = mod.validate_shift_swap(_shifts(), "s1", "s2", pto_windows=pto)
    assert blocked["approved"] is False
    assert len(blocked["pto_conflicts"]) == 1


def test_propose_conflict_free_swaps() -> None:
    pto = {"carol": [{"start": "2026-12-01T00:00:00Z", "end": "2026-12-01T23:59:00Z"}]}
    res = mod.propose_conflict_free_swaps(_shifts(), "s1", ["bob", "carol", "dave"], pto_windows=pto)
    names = [o["candidate"] for o in res["options"]]
    assert "carol" not in names
    assert "dave" in names


def test_compute_equity_report_holidays_and_weekends() -> None:
    rep = mod.compute_equity_report(_shifts(), holidays=["2026-12-01"])
    assert rep["fair"] is True
    assert rep["stats"]["alice"]["holiday_shifts"] == 1
    assert rep["stats"]["carol"]["weekend_shifts"] == 1


def test_check_timezone_handoff() -> None:
    ok = mod.check_timezone_handoff("2026-12-26T09:00:00Z", "2026-12-26T14:00:00Z", "UTC", "UTC+08:00")
    assert ok["friendly_handoff"] is True

    awkward = mod.check_timezone_handoff("2026-12-26T09:00:00Z", "2026-12-26T09:30:00Z", "UTC", "UTC-05:00")
    assert awkward["friendly_handoff"] is False


def test_consecutive_days_exceeded() -> None:
    shifts = [
        {"id": f"d{i}", "responder": "alice", "start": f"2026-12-0{i}T09:00:00Z", "end": f"2026-12-0{i}T17:00:00Z"}
        for i in range(1, 7)
    ]
    res = mod.validate_schedule_fairness(shifts, max_consecutive_days=5)
    assert any(v["code"] == "CONSECUTIVE_DAYS_EXCEEDED" for v in res["violations"])


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("validate_shift_swap", {"shifts": _shifts(), "shift_a_id": "s1", "shift_b_id": "s1"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"shifts": _shifts()})
    assert mod.main(["--tool", "compute_equity_report", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["responder_count"] == 3
