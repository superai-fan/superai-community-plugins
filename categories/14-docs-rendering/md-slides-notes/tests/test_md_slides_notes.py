"""Unit tests for md-slides-notes plugin."""

from __future__ import annotations

import json

import pytest

from src.md_slides_notes import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_talk_schedule,
    handle_tool_call,
    main,
    parse_slide_notes,
    render_presenter_html,
    render_presenter_markdown,
)

DECK = """---
title: Architecture Review
---
# Opening

Welcome slide.
<!-- duration: 60s -->
Note: Hello everyone and welcome to our architecture review session.

---
# System Design

```yaml
sep: ---
```

<!-- note: 下面介绍核心模块设计与数据流转过程。 -->

---
# Q&A

Questions welcome.
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-md-slides-notes"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_slide_notes",
        "compute_talk_schedule",
        "render_presenter_markdown",
        "render_presenter_html",
    }


def test_parse_slide_notes_handles_frontmatter_and_fences() -> None:
    res = parse_slide_notes(DECK)
    assert res["slide_count"] == 3
    assert res["slides_with_notes"] == 2
    assert res["missing_note_slides"] == [3]
    assert res["slides"][0]["explicit_seconds"] == 60.0
    assert res["slides"][1]["note_cjk_chars"] > 0


def test_compute_talk_schedule_on_time_and_overtime() -> None:
    ok = compute_talk_schedule(DECK, target_minutes=5.0, transition_sec=5.0)
    assert ok["overtime"] is False
    assert ok["schedule"][0]["start_cue"] == "00:00"
    assert ok["schedule"][0]["end_cue"] == "01:00"

    tight = compute_talk_schedule(DECK, target_minutes=1.0, transition_sec=5.0)
    assert tight["overtime"] is True
    assert any("exceeds" in w for w in tight["warnings"])


def test_render_presenter_markdown() -> None:
    out = render_presenter_markdown(DECK, target_minutes=5.0, title="Arch Talk")
    assert "# Arch Talk" in out["markdown"]
    assert "`00:00-01:00`" in out["markdown"]
    assert "No speaker note provided" in out["markdown"]


def test_render_presenter_html_escaped_zero_cdn() -> None:
    xss_deck = "# Slide <1>\nNote: Check <b>tags</b>.\n"
    out = render_presenter_html(xss_deck, target_minutes=2.0, title="A & B")
    assert "A &amp; B" in out["html"]
    assert "Slide &lt;1&gt;" in out["html"]
    assert "&lt;b&gt;tags&lt;/b&gt;" in out["html"]
    assert "<script" not in out["html"].lower()
    assert "https://" not in out["html"]


def test_duration_minutes_unit() -> None:
    md = "# Deep Dive\n<!-- duration: 2m -->\nNote: Detailed walkthrough.\n"
    sched = compute_talk_schedule(md, target_minutes=5.0)
    assert sched["schedule"][0]["duration_seconds"] == 120.0
    assert sched["schedule"][0]["estimate_source"] == "explicit"


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="target_minutes"):
        compute_talk_schedule(DECK, target_minutes=0)
    with pytest.raises(ValueError, match="speaking rates"):
        compute_talk_schedule(DECK, en_wpm=-10)
    with pytest.raises(ValueError, match="transition_sec"):
        compute_talk_schedule(DECK, transition_sec=-1)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("parse_slide_notes", {"markdown": DECK})
    assert res["slide_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
