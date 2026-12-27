"""Tests for calendar-room-opt plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import calendar_room_opt as mod


def _rooms() -> list[dict]:
    return [
        {"id": "R-SMALL", "capacity": 4, "equipment": ["tv"], "floor": 1},
        {"id": "R-MED", "capacity": 8, "equipment": ["tv", "mic"], "floor": 2},
        {"id": "R-BOARD", "capacity": 16, "equipment": ["tv", "mic", "cam"], "floor": 2},
    ]


def _bookings() -> list[dict]:
    return [
        {"id": "B1", "start": "09:00", "end": "10:00", "attendees": 3, "equipment": ["tv"], "preferred_floor": 1},
        {"id": "B2", "start": "09:30", "end": "10:30", "attendees": 7, "equipment": ["tv", "mic"]},
        {"id": "B3", "start": "11:00", "end": "12:00", "attendees": 14, "equipment": ["cam"]},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-calendar-room-opt"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_assign_rooms_best_fit() -> None:
    res = mod.assign_rooms(_rooms(), _bookings(), buffer_minutes=10, strategy="best_fit")
    assert res["assigned_count"] == 3
    assert res["unassigned_count"] == 0
    mapping = {a["booking_id"]: a["room_id"] for a in res["assignments"]}
    assert mapping == {"B1": "R-SMALL", "B2": "R-MED", "B3": "R-BOARD"}
    assert res["total_wasted_seats"] == 4


def test_assign_rooms_unassigned_reasons() -> None:
    bookings = [
        {"id": "BIG", "start": "10:00", "end": "11:00", "attendees": 30},
        {"id": "NOEQ", "start": "10:00", "end": "11:00", "attendees": 2, "equipment": ["proj"]},
    ]
    res = mod.assign_rooms(_rooms(), bookings)
    reasons = {u["booking_id"]: u["reason"] for u in res["unassigned"]}
    assert reasons == {"BIG": "insufficient_capacity", "NOEQ": "missing_equipment"}


def test_detect_room_conflicts_and_buffer() -> None:
    bookings = [
        {"id": "B1", "room_id": "R-MED", "host": "alice", "start": "09:00", "end": "10:00", "attendees": 4},
        {"id": "B2", "room_id": "R-MED", "host": "bob", "start": "10:05", "end": "11:00", "attendees": 4},
        {"id": "B3", "room_id": "R-SMALL", "host": "alice", "start": "09:30", "end": "10:15", "attendees": 2},
    ]
    res = mod.detect_room_conflicts(bookings, buffer_minutes=10)
    assert res["has_conflicts"] is True
    types = {(c["scope"], c["type"]) for c in res["conflicts"]}
    assert ("room", "buffer_violation") in types
    assert ("host", "overlap") in types


def test_analyze_fragmentation() -> None:
    bookings = [
        {"id": "B1", "room_id": "R-SMALL", "start": "08:20", "end": "10:00", "attendees": 2},
        {"id": "B2", "room_id": "R-SMALL", "start": "10:15", "end": "12:00", "attendees": 2},
    ]
    res = mod.analyze_fragmentation(_rooms()[:1], bookings, day_start="08:00", day_end="14:00", min_usable_gap=30)
    st = res["rooms"][0]
    assert st["booked_minutes"] == 205
    assert st["unusable_gap_count"] == 2
    assert st["largest_free_block"] == 120


def test_suggest_room_relocations() -> None:
    bookings = [
        {"id": "B1", "room_id": "R-BOARD", "start": "09:00", "end": "10:00", "attendees": 3, "equipment": ["tv"]},
        {"id": "B2", "room_id": "R-MED", "start": "13:00", "end": "14:00", "attendees": 5},
        {"id": "B3", "room_id": "R-MED", "start": "13:30", "end": "14:30", "attendees": 5},
    ]
    res = mod.suggest_room_relocations(_rooms(), bookings, oversize_ratio=2.0)
    reasons = {s["booking_id"]: s["reason"] for s in res["suggestions"]}
    assert reasons["B1"] == "reclaim_oversized_room"
    assert reasons["B3"] == "resolve_conflict"


def test_render_schedule_markdown_and_errors() -> None:
    bookings = [{"id": "B1", "room_id": "R-SMALL", "start": "09:00", "end": "10:00", "attendees": 2}]
    md = mod.render_schedule_markdown(_rooms(), bookings, title="Team Rooms")
    assert "# Team Rooms" in md["content"]
    assert "| R-SMALL |" in md["content"]
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("assign_rooms", {"rooms": _rooms(), "bookings": [{"id": "BAD", "start": "11:00", "end": "10:00"}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "assign_rooms", "--args", json.dumps({"rooms": _rooms(), "bookings": _bookings()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["assigned_count"] == 3
