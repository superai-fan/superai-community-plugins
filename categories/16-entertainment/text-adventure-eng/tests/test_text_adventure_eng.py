"""Tests for text-adventure-eng plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import text_adventure_eng as mod  # noqa: E402


def test_start_story_initial_state() -> None:
    res = mod.handle_tool("start_story", {})
    assert res["ok"] is True
    data = res["result"]
    assert data["room_id"] == "atrium"
    assert data["state"]["turn"] == 0
    assert data["state"]["inventory"] == []
    choice_ids = [c["id"] for c in data["available_choices"]]
    assert "go_workbench" in choice_ids
    assert "unlock_gate" not in choice_ids


def test_full_playthrough_with_flags_and_items() -> None:
    s0 = mod.start_story()
    s1 = mod.step_story(s0["state"], "go_workbench")
    assert s1["room_id"] == "workbench"
    s2 = mod.step_story(s1["state"], "take_key")
    assert "brass_key" in s2["state"]["inventory"]
    s3 = mod.step_story(s2["state"], "read_note")
    assert s3["state"]["flags"]["read_diagram"] is True
    s4 = mod.step_story(s3["state"], "back_atrium")
    s5 = mod.step_story(s4["state"], "unlock_gate")
    assert s5["room_id"] == "garden"
    assert s5["ending"] is True
    assert "brass_key" not in s5["state"]["inventory"]
    s6 = mod.step_story(s5["state"], "ring_chime")
    assert s6["state"]["flags"]["secret_ending"] is True


def test_snapshot_roundtrip_and_tamper_detection() -> None:
    s0 = mod.start_story()
    s1 = mod.step_story(s0["state"], "go_workbench")
    restored = mod.handle_tool("load_snapshot", {"snapshot": s1["snapshot"]})
    assert restored["ok"] is True
    assert restored["result"]["room_id"] == "workbench"

    tampered = json.loads(s1["snapshot"])
    tampered["state"]["inventory"].append("brass_key")
    bad = mod.handle_tool("load_snapshot", {"snapshot": json.dumps(tampered)})
    assert bad["ok"] is False
    assert "checksum" in bad["error"].lower()


def test_validate_sample_story_is_valid() -> None:
    res = mod.handle_tool("validate_story", {})
    assert res["ok"] is True
    report = res["result"]
    assert report["valid"] is True
    assert report["unreachable_rooms"] == []
    assert report["room_count"] == 3


def test_validate_custom_story_detects_issues() -> None:
    broken = {
        "title": "Broken",
        "start_room": "a",
        "rooms": {
            "a": {
                "name": "A",
                "choices": [
                    {"id": "dup", "label": "Go", "target": "missing"},
                    {"id": "dup", "label": "Go2", "target": "b"},
                ],
            },
            "b": {"name": "B", "choices": []},
            "c": {"name": "C", "choices": []},
        },
    }
    report = mod.validate_story(broken)
    assert report["valid"] is False
    assert len(report["errors"]) >= 2
    assert "c" in report["unreachable_rooms"]


def test_error_handling_for_invalid_choice_and_tool() -> None:
    s0 = mod.start_story()
    locked = mod.handle_tool("step_story", {"state": s0["state"], "choice_id": "unlock_gate"})
    assert locked["ok"] is False
    missing = mod.handle_tool("step_story", {"state": s0["state"], "choice_id": "nope"})
    assert missing["ok"] is False
    unknown = mod.handle_tool("nonexistent_tool", {})
    assert unknown["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == "superai-text-adventure-eng"
    assert len(out["tools"]) == 4

    assert mod.main(["--tool", "validate_story", "--args", "{}"]) == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["ok"] is True
    assert out2["result"]["valid"] is True


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-text-adventure-eng"
    assert manifest["category"] == "娱乐"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14
