"""Unit tests for slides-outline-qa plugin."""

from __future__ import annotations

import json

import pytest

from src.slides_outline_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_slide_outline,
    check_pacing_budget,
    generate_scqa_outline,
    handle_tool_call,
    main,
    render_outline_review_markdown,
)


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-slides-outline-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_slide_outline",
        "check_pacing_budget",
        "generate_scqa_outline",
        "render_outline_review_markdown",
    }


def test_generate_scqa_outline_passes_audit_100() -> None:
    deck = generate_scqa_outline(preset="board_update", target_minutes=15.0)
    assert deck["slide_count"] == 5
    audit = audit_slide_outline(deck["slides"])
    assert audit["score"] == 100
    assert audit["grade"] == "A"


def test_audit_slide_outline_detects_vague_and_overload() -> None:
    slides = [
        {"title": "Overview", "bullets": ["1", "2", "3", "4", "5", "6"]},
        {"title": "Metrics", "bullets": ["a"]},
    ]
    res = audit_slide_outline(slides, max_bullets_per_slide=5)
    assert res["score"] < 70
    codes = {f["code"] for f in res["findings"]}
    assert "VAGUE_TITLE" in codes
    assert "BULLET_OVERLOAD" in codes
    assert "MISSING_TOP_ANSWER" in codes
    assert "MISSING_ASK" in codes


def test_check_pacing_budget_flags_rushed_and_long() -> None:
    slides = [
        {"title": "Fast intro", "minutes": 0.2},
        {"title": "Deep dive", "minutes": 6.5},
    ]
    pacing = check_pacing_budget(slides, target_minutes=5.0)
    assert pacing["pace_status"] == "over_budget"
    assert pacing["slides"][0]["status"] == "too_fast"
    assert pacing["slides"][1]["status"] == "too_long"


def test_check_pacing_on_budget() -> None:
    deck = generate_scqa_outline(preset="product_pitch", target_minutes=12.0)
    pacing = check_pacing_budget(deck["slides"], target_minutes=12.0)
    assert pacing["pace_status"] == "on_budget"


def test_render_outline_review_markdown() -> None:
    deck = generate_scqa_outline(preset="incident_review", target_minutes=10.0)
    out = render_outline_review_markdown(deck["slides"], target_minutes=10.0, title="Postmortem Deck")
    assert "# Postmortem Deck" in out["markdown"]
    assert "`on_budget`" in out["markdown"]


def test_invalid_preset_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported preset"):
        generate_scqa_outline(preset="sales_demo")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("generate_scqa_outline", {"preset": "board_update"})
    assert out["slide_count"] == 5
