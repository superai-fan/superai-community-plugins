"""Unit tests for md-section-split plugin."""

from __future__ import annotations

import json

import pytest

from src.md_section_split import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_sidebar_index,
    estimate_split_plan,
    handle_tool_call,
    main,
    merge_chapter_bundle,
    split_markdown_sections,
)

GUIDE = """Intro paragraph explaining the handbook.

## Getting Started
Install the tool and verify setup steps.

## Core Concepts
```md
## Not a split heading
```
Learn the key data models here.

## Getting Started
Duplicate title gets unique slug suffix.
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-md-section-split"
    assert {t["name"] for t in TOOL_SPEC} == {
        "split_markdown_sections",
        "build_sidebar_index",
        "estimate_split_plan",
        "merge_chapter_bundle",
    }


def test_split_markdown_sections_nav_and_frontmatter() -> None:
    res = split_markdown_sections(GUIDE, split_level=2)
    assert res["chapter_count"] == 4
    ch0, ch1, ch2, ch3 = res["chapters"]
    assert ch0["prev"] is None
    assert ch0["next"] == ch1["filename"]
    assert ch3["slug"] == "getting-started-2"
    assert "order: 2" in ch1["content"]
    assert "## Not a split heading" in ch2["content"]


def test_build_sidebar_index() -> None:
    idx = build_sidebar_index(GUIDE, title="Handbook")
    assert idx["item_count"] == 4
    assert "# Handbook" in idx["index_markdown"]
    assert "[Core Concepts](./03-core-concepts.md)" in idx["index_markdown"]


def test_estimate_split_plan() -> None:
    plan = estimate_split_plan(GUIDE)
    assert plan["chapter_count"] == 4
    assert plan["total_units"] > 0
    assert plan["warnings"]


def test_merge_chapter_bundle_roundtrip() -> None:
    split = split_markdown_sections(GUIDE, split_level=2)
    merged = merge_chapter_bundle(split["chapters"], book_title="Full Book")
    assert merged["chapter_count"] == 4
    assert "# Full Book" in merged["markdown"]
    assert "## Core Concepts" in merged["markdown"]
    assert "prev:" not in merged["markdown"]


def test_no_frontmatter_or_nav() -> None:
    res = split_markdown_sections(GUIDE, include_frontmatter=False, include_nav=False)
    assert not res["chapters"][0]["content"].startswith("---")
    assert "<-" not in res["chapters"][1]["content"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="split_level"):
        split_markdown_sections(GUIDE, split_level=0)
    with pytest.raises(ValueError, match="must be a string"):
        split_markdown_sections(123)  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_sidebar_index", {"markdown": GUIDE})
    assert res["item_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
