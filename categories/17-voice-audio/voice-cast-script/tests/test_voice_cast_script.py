"""Unit tests for voice-cast-script plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_actor_cue_sheet,
    compute_character_stats,
    handle_tool_call,
    parse_drama_script,
    validate_cast_roster,
)

DRAMA_MD = """## Scene 1: Control Room
[SFX: Radio static fades in]
ALICE: (urgent) Are the backup transmitters online?
BOB: Yes, channel two is steady and clear.
[SFX: Relay click]

## Scene 2: Rooftop
ALICE: Wait for the signal before switching over.
CAROL: Copy that, standing by!
"""

FOUNTAIN_SAMPLE = """INT. STUDIO - NIGHT

NARRATOR
(softly)
The rain never stopped on the harbor.

DETECTIVE
We have one last tape to check.
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-voice-cast-script"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_drama_script",
        "validate_cast_roster",
        "compute_character_stats",
        "build_actor_cue_sheet",
    }


def test_parse_markdown_drama_script() -> None:
    parsed = parse_drama_script(DRAMA_MD)
    assert parsed["scene_count"] == 2
    assert parsed["sfx_count"] == 2
    assert parsed["dialogue_count"] == 4
    assert parsed["character_count"] == 3
    assert parsed["total_duration_sec"] > 6.0


def test_parse_fountain_style_blocks() -> None:
    parsed = parse_drama_script(FOUNTAIN_SAMPLE)
    assert parsed["scene_count"] == 1
    assert parsed["dialogue_count"] == 2
    first = parsed["events"][0]
    assert first["character"] == "NARRATOR"
    assert first["direction"] == "softly"


def test_validate_cast_roster_passes_and_flags_issues() -> None:
    ok_roster = {"Alice": "Actor A", "Bob": "Actor B", "Carol": "Actor C"}
    assert validate_cast_roster(DRAMA_MD, ok_roster)["passed"] is True

    bad_roster = {"Alice": "Actor A", "Bob": "", "Dave": "Actor D"}
    rep = validate_cast_roster(DRAMA_MD, bad_roster)
    assert rep["passed"] is False
    assert "CAROL" in rep["missing_from_roster"]
    assert "BOB" in rep["unassigned_actors"]
    assert "DAVE" in rep["unused_roster"]


def test_compute_character_stats_ranking_and_shares() -> None:
    stats = compute_character_stats(DRAMA_MD)
    assert stats["character_count"] == 3
    assert stats["characters"][0]["character"] == "ALICE"
    assert stats["characters"][0]["lines"] == 2
    assert stats["characters"][0]["scene_count"] == 2
    ratio_sum = sum(c["talk_share_pct"] for c in stats["characters"])
    assert 99.0 <= ratio_sum <= 101.0


def test_build_actor_cue_sheet_includes_cue_in() -> None:
    sheet = build_actor_cue_sheet(DRAMA_MD, "carol", actor_name="Lin Mei", include_cue_in=True)
    assert sheet["character"] == "CAROL"
    assert sheet["cue_count"] == 1
    assert "# Cue Sheet: CAROL (Lin Mei)" in sheet["markdown"]
    assert "Cue-in (ALICE)" in sheet["markdown"]
    assert "Copy that, standing by!" in sheet["markdown"]


def test_chinese_dialogue_parsing_and_stats() -> None:
    zh = "### 第一幕\n林夕：你听到楼下的脚步声了吗？\n陈默：听到了，别开灯。"
    stats = compute_character_stats(zh)
    assert stats["character_count"] == 2
    assert sum(c["cjk_char_count"] for c in stats["characters"]) > 12


def test_handle_tool_call_and_error_cases() -> None:
    out = handle_tool_call("compute_character_stats", {"script": DRAMA_MD})
    assert out["character_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="not found"):
        build_actor_cue_sheet(DRAMA_MD, "NOBODY")
    with pytest.raises(ValueError, match="non-empty"):
        parse_drama_script("   ")
