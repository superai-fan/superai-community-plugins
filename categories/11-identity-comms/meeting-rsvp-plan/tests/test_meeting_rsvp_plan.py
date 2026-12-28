"""Tests for meeting-rsvp-plan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import meeting_rsvp_plan as mod


def _attendees() -> list[dict]:
    return [
        {
            "name": "Alice",
            "role": "required",
            "timezone": "UTC",
            "work_start": "09:00",
            "work_end": "17:00",
            "busy": [{"start": "2026-12-26T09:00:00Z", "end": "2026-12-26T11:00:00Z"}],
        },
        {
            "name": "Bob",
            "role": "required",
            "timezone": "UTC+08:00",
            "work_start": "09:00",
            "work_end": "21:00",
            "busy": [],
        },
        {
            "name": "Carol",
            "role": "optional",
            "timezone": "UTC-05:00",
            "work_start": "08:00",
            "work_end": "18:00",
            "busy": [{"start": "2026-12-26T12:00:00Z", "end": "2026-12-26T13:00:00Z"}],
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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-meeting-rsvp-plan"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_find_available_slots_avoids_busy_and_prefers_work_hours() -> None:
    res = mod.find_available_slots(_attendees(), "2026-12-26T09:00:00Z", "2026-12-26T15:00:00Z", duration_minutes=60, step_minutes=60, top_n=3)
    top = res["recommended_slots"][0]
    assert top["all_required_free"] is True
    assert top["busy_attendees"] == []
    assert top["start"] == "2026-12-26T11:00:00Z" or top["start"] == "2026-12-26T13:00:00Z"


def test_check_rsvp_quorum_met_and_blocked() -> None:
    met = mod.check_rsvp_quorum(
        [
            {"name": "Alice", "role": "required", "rsvp": "accepted"},
            {"name": "Bob", "role": "required", "rsvp": "accepted"},
            {"name": "Carol", "role": "optional", "rsvp": "declined"},
        ],
        require_all_required=True,
        min_optional_ratio=0.0,
    )
    assert met["quorum_met"] is True

    blocked = mod.check_rsvp_quorum(
        [
            {"name": "Alice", "role": "required", "rsvp": "accepted"},
            {"name": "Bob", "role": "required", "rsvp": "needs_action"},
        ]
    )
    assert blocked["quorum_met"] is False
    assert blocked["missing_required"] == ["Bob"]


def test_convert_slot_timezones() -> None:
    res = mod.convert_slot_timezones("2026-12-26T10:00:00Z", "2026-12-26T11:00:00Z", ["UTC", "UTC+08:00", "UTC-05:00"])
    assert res["duration_minutes"] == 60.0
    by_tz = {v["timezone"]: v for v in res["views"]}
    assert by_tz["UTC"]["business_hours"] is True
    assert by_tz["UTC-05:00"]["business_hours"] is False  # 05:00-06:00


def test_merge_busy_intervals() -> None:
    res = mod.merge_busy_intervals([
        {"start": "2026-12-26T10:00:00Z", "end": "2026-12-26T11:00:00Z"},
        {"start": "2026-12-26T10:30:00Z", "end": "2026-12-26T11:30:00Z"},
        {"start": "2026-12-26T13:00:00Z", "end": "2026-12-26T13:30:00Z"},
    ])
    assert res["merged_count"] == 2
    assert res["total_busy_minutes"] == 120.0


def test_score_candidate_slots_ranks_required_first() -> None:
    slots = [
        {"start": "2026-12-26T09:00:00Z", "end": "2026-12-26T10:00:00Z"},  # Alice busy
        {"start": "2026-12-26T11:00:00Z", "end": "2026-12-26T12:00:00Z"},  # all required free
    ]
    res = mod.score_candidate_slots(slots, _attendees())
    assert res["ranked_slots"][0]["start"] == "2026-12-26T11:00:00Z"


def test_invalid_inputs_and_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("check_rsvp_quorum", {"attendees": [{"name": "A", "rsvp": "maybe"}]})["ok"] is False
    assert mod.handle_tool("merge_busy_intervals", {"intervals": [{"start": "2026-12-26T12:00:00Z", "end": "2026-12-26T11:00:00Z"}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"slot_start": "2026-12-26T10:00:00Z", "slot_end": "2026-12-26T10:30:00Z", "timezones": ["UTC"]})
    assert mod.main(["--tool", "convert_slot_timezones", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["duration_minutes"] == 30.0
