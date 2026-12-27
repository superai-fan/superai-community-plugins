"""Unit tests for podcast-guest-kit plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_guest_brief,
    build_thank_you_kit,
    generate_tech_checklist,
    handle_tool_call,
    validate_question_timing,
)

GOOD_QUESTIONS = [
    {"phase": "warmup", "minutes": 5, "prompt": "What sparked your interest in audio engineering?"},
    {"phase": "core", "minutes": 15, "prompt": "How do you balance loudness and dynamics for mobile listeners?"},
    {"phase": "core", "minutes": 12, "prompt": "Walk us through your subtitle sync quality checklist."},
    {"phase": "closing", "minutes": 6, "prompt": "Where can listeners learn more about your work?"},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-podcast-guest-kit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_guest_brief",
        "validate_question_timing",
        "generate_tech_checklist",
        "build_thank_you_kit",
    }


def test_validate_question_timing_good_arc() -> None:
    rep = validate_question_timing(GOOD_QUESTIONS, target_minutes=45, buffer_minutes=5)
    assert rep["passed"] is True
    assert rep["total_minutes"] == 38.0
    assert rep["buffer_remaining_minutes"] == 7.0
    assert rep["warning_count"] == 0


def test_validate_question_timing_flags_overrun_and_closed_questions() -> None:
    bad_qs = [
        {"phase": "core", "minutes": 25, "prompt": "Do you like Python?"},
        {"phase": "core", "minutes": 25, "prompt": "Is mono better?"},
    ]
    rep = validate_question_timing(bad_qs, target_minutes=40)
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "over_target_runtime" in codes
    assert "closed_question" in codes
    assert "missing_warmup" in codes
    assert "missing_closing" in codes


def test_generate_tech_checklist_formats() -> None:
    remote = generate_tech_checklist(format="remote", include_video=True)
    studio = generate_tech_checklist(format="in_studio")
    panel = generate_tech_checklist(format="panel")
    assert any(i["category"] == "video" for i in remote["items"])
    assert any(i["category"] == "network" for i in remote["items"])
    assert any("multitrack" in i["item"].lower() for i in panel["items"])
    assert studio["item_count"] >= 7


def test_build_guest_brief_markdown() -> None:
    brief = build_guest_brief(
        show_name="Signal Craft",
        episode_topic="Pure Python Audio Tooling",
        guest_name="Dr. Lin",
        guest_bio="DSP researcher and open-source maintainer.",
        questions=GOOD_QUESTIONS,
        target_minutes=45,
        recording_date="2026-07-02",
        recording_format="remote",
        host_name="Alex",
    )
    assert brief["timing_passed"] is True
    assert "# Guest Prep Brief: Signal Craft" in brief["markdown"]
    assert "Dr. Lin" in brief["markdown"]
    assert "## Conversation Arc" in brief["markdown"]
    assert "## Tech & Prep Checklist" in brief["markdown"]


def test_build_thank_you_kit_bilingual() -> None:
    kit = build_thank_you_kit(
        show_name="Signal Craft",
        episode_title="Stereo Field Mastery",
        guest_name="Dr. Lin",
        episode_url="https://example.org/ep21",
        key_takeaways=["Check phase before mono fold-down"],
        host_name="Alex",
    )
    assert "https://example.org/ep21" in kit["email_en"]
    assert "感谢做客" in kit["email_zh"]
    assert "#SignalCraft" in kit["share_post_en"]
    assert "欢迎收听" in kit["share_post_zh"]


def test_validate_under_target_runtime() -> None:
    short_qs = [{"phase": "warmup", "minutes": 5, "prompt": "What are we building today?"}]
    rep = validate_question_timing(short_qs, target_minutes=40)
    assert any(i["code"] == "under_target_runtime" for i in rep["issues"])


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("generate_tech_checklist", {"format": "remote"})
    assert out["item_count"] >= 8
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported format"):
        generate_tech_checklist(format="livestream")
    with pytest.raises(ValueError, match="non-empty"):
        validate_question_timing([])
