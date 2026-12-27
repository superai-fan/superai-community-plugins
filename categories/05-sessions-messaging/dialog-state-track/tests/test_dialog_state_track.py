"""Tests for dialog-state-track plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dialog_state_track as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _trip_schema() -> dict:
    return {
        "required": ["city", "date", "guests"],
        "require_confirmation": True,
        "slots": {
            "city": {"type": "string", "enum": ["Tokyo", "Osaka", "Kyoto"]},
            "date": {"type": "date"},
            "guests": {"type": "integer", "min": 1, "max": 10},
        },
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dialog-state-track"
    assert manifest["slug"] == "dialog-state-track"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_track_conversation_slots_with_correction_and_confirm() -> None:
    turns = [
        {"role": "user", "intent": "book_trip", "slots": {"city": "Tokyo", "guests": 2}, "content": "Book trip on 2026-06-10"},
        {"role": "user", "slots": {"city": "Osaka"}, "content": "Actually change city to Osaka."},
        {"role": "user", "content": "Yes, confirmed!"},
    ]
    res = mod.track_conversation_slots(turns, schema=_trip_schema())
    st = res["state"]
    assert st["intent"] == "book_trip"
    assert st["slots"] == {"city": "Osaka", "guests": 2, "date": "2026-06-10"}
    assert st["override_count"] == 1
    assert st["confirmed"] is True
    assert st["status"] == "completed"
    assert res["validation"]["complete"] is True


def test_update_dialog_state_reset_and_override_clears_confirmation() -> None:
    s1 = mod.update_dialog_state(None, {"intent": "order", "slots": {"item": "tea"}, "confirmed": True})["state"]
    assert s1["confirmed"] is True
    s2 = mod.update_dialog_state(s1, {"slots": {"item": "coffee"}})["state"]
    assert s2["confirmed"] is False
    assert s2["override_count"] == 1
    s3 = mod.update_dialog_state(s2, {"reset": True, "intent": "refund"})["state"]
    assert s3["slots"] == {}
    assert s3["intent"] == "refund"


def test_validate_dialog_state_checks_types_enums_and_ranges() -> None:
    bad_state = {"intent": "book_trip", "slots": {"city": "Berlin", "date": "not-a-date", "guests": 25}}
    val = mod.validate_dialog_state(bad_state, _trip_schema())
    assert val["valid"] is False
    assert val["complete"] is False
    assert len(val["invalid_slots"]) == 3


def test_next_clarifying_prompt_progression() -> None:
    schema = _trip_schema()
    p1 = mod.next_clarifying_prompt({"slots": {"city": "Tokyo"}}, schema, language="en")
    assert p1["action"] == "request_slot"
    assert p1["target_slot"] == "date"

    p2 = mod.next_clarifying_prompt({"slots": {"city": "Tokyo", "date": "2026-06-01", "guests": 99}}, schema, language="zh")
    assert p2["action"] == "clarify_invalid"
    assert p2["target_slot"] == "guests"

    p3 = mod.next_clarifying_prompt({"slots": {"city": "Tokyo", "date": "2026-06-01", "guests": 2}, "confirmed": False}, schema, language="en")
    assert p3["action"] == "confirm_all"

    p4 = mod.next_clarifying_prompt({"slots": {"city": "Tokyo", "date": "2026-06-01", "guests": 2}, "confirmed": True}, schema, language="en")
    assert p4["action"] == "complete"
    assert p4["complete"] is True


def test_inline_kv_extraction_and_cancel() -> None:
    res = mod.track_conversation_slots(
        [{"role": "user", "content": "city=Kyoto guests=3 date=2026-07-04"}],
        schema=_trip_schema(),
    )
    assert res["state"]["slots"] == {"city": "Kyoto", "guests": "3", "date": "2026-07-04"}
    assert res["validation"]["valid"] is True

    cancelled = mod.update_dialog_state(res["state"], {"content": "Cancel everything."})
    assert cancelled["state"]["status"] == "cancelled"
    assert cancelled["state"]["confirmed"] is False


def test_summarize_dialog_state_markdown_and_json() -> None:
    state = {"intent": "book_trip", "turn_count": 3, "slots": {"city": "Tokyo", "date": "2026-06-10", "guests": 2}, "confirmed": True, "status": "completed"}
    md = mod.summarize_dialog_state(state, _trip_schema(), fmt="markdown")
    assert "# Dialog State Summary — book_trip" in md["rendered"]
    assert "`Tokyo`" in md["rendered"]

    js = mod.summarize_dialog_state(state, _trip_schema(), fmt="json")
    assert json.loads(js["rendered"])["state"]["confirmed"] is True


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("track_conversation_slots", {"turns": []})["ok"] is False
    assert mod.handle_tool("next_clarifying_prompt", {"state": {}, "schema": {}, "language": "fr"})["ok"] is False
    assert mod.handle_tool("summarize_dialog_state", {"state": {}, "fmt": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "validate_dialog_state",
        "--args", json.dumps({"state": {"slots": {"city": "Tokyo"}}, "schema": {"required": ["city"]}}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["complete"] is True
