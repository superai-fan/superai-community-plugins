"""Unit tests for slide-deck-compiler plugin."""

from __future__ import annotations

import json

import pytest

from src.slide_deck_compiler import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_html_deck,
    estimate_talk_time,
    handle_tool_call,
    lint_deck_density,
    main,
    parse_deck,
)

SAMPLE_DECK = """---
title: Architecture Review
author: Engineering Team
date: 2026-12-26
theme: ocean
target_minutes: 5
---
# Architecture Review

Quarterly platform briefing

Note: Welcome everyone and set expectations.

---

## Key Comparison

### Before
- Monolith deployments
- Manual rollback

|||

### After
- Modular services
- Automated canary checks

:::notes
Highlight deployment frequency gains and lower recovery time.
:::

---

## Code Sample

```python
def greet(name: str) -> str:
    return f"Hello {name}"
```
---
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-slide-deck-compiler"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_deck",
        "build_html_deck",
        "lint_deck_density",
        "estimate_talk_time",
    }


def test_parse_deck_frontmatter_columns_and_notes() -> None:
    parsed = parse_deck(SAMPLE_DECK)
    assert parsed["metadata"]["title"] == "Architecture Review"
    assert parsed["metadata"]["theme"] == "ocean"
    assert parsed["slide_count"] == 3
    assert parsed["slides"][0]["layout"] == "title"
    assert "Welcome everyone" in parsed["slides"][0]["notes"]
    assert parsed["slides"][1]["layout"] == "two-column"
    assert len(parsed["slides"][1]["columns"]) == 2
    assert "deployment frequency" in parsed["slides"][1]["notes"]
    assert parsed["slides"][2]["layout"] == "code"


def test_parse_deck_ignores_hr_inside_code_fence() -> None:
    md = "# Slide One\n```yaml\n---\nkey: val\n```\n---\n# Slide Two"
    parsed = parse_deck(md)
    assert parsed["slide_count"] == 2
    assert "key: val" in parsed["slides"][0]["content"]


def test_build_html_deck_zero_cdn_and_blocks_js_links() -> None:
    md = "# Title\n[bad](javascript:alert(1)) and [ok](https://api.example.com/docs)\n\n---\n\n## Table\n| A | B |\n| - | - |\n| 1 | 2 |"
    built = build_html_deck(md, theme="dark")
    doc = built["html"]
    assert "<!DOCTYPE html>" in doc
    assert "javascript:" not in doc
    assert "https://api.example.com/docs" in doc
    assert "<script src=" not in doc
    assert "<table>" in doc


def test_build_html_deck_invalid_theme_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported theme"):
        build_html_deck("# Hello", theme="neon-unknown")


def test_lint_deck_density_detects_issues() -> None:
    bullets = "\n".join(f"- Point {i} " + ("detail " * 18) for i in range(8))
    md = f"No heading here\n{bullets}\n---\n## Split\n" + ("word " * 30) + "\n|||\nshort"
    report = lint_deck_density(md, max_words=80, max_bullets=5, max_bullet_chars=60)
    codes = {i["code"] for i in report["issues"]}
    assert "MISSING_TITLE" in codes
    assert "HIGH_DENSITY" in codes
    assert "TOO_MANY_BULLETS" in codes
    assert "LONG_BULLET" in codes
    assert "UNBALANCED_COLUMNS" in codes
    assert report["score"] < 80


def test_estimate_talk_time_bilingual_and_target() -> None:
    md = "# 第一页\n" + ("演讲内容" * 55) + "\n---\n## Slide 2\n" + ("word " * 140)
    est = estimate_talk_time(md, en_wpm=140, zh_cpm=220, target_minutes=2.0)
    assert est["slide_count"] == 2
    assert est["total_minutes"] == pytest.approx(2.0, abs=0.2)
    assert est["pace_status"] == "on_target"


def test_estimate_talk_time_invalid_rates() -> None:
    with pytest.raises(ValueError, match="must be positive"):
        estimate_talk_time("# Hello", en_wpm=0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
    parsed = handle_tool_call("parse_deck", {"markdown": "# Solo"})
    assert parsed["slide_count"] == 1
