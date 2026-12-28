"""Unit tests for md-book-assembler plugin."""

from __future__ import annotations

import json

import pytest

from src.md_book_assembler import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_glossary_links,
    assemble_book_manifest,
    check_cross_chapter_links,
    handle_tool_call,
    main,
    render_single_file_html_book,
)

CHAPTERS = [
    {
        "id": "ch1",
        "filename": "intro.md",
        "title": "Introduction",
        "markdown": "# Introduction\nThis guide covers Idempotency and `Idempotency` in code.\nSee [next](setup.md#install).",
    },
    {
        "id": "ch2",
        "filename": "setup.md",
        "title": "Setup",
        "markdown": "## Install\nConfigure Idempotency safely.\n[glossary](#glossary-idempotency)",
    },
]

GLOSSARY = [
    {"term": "Idempotency", "definition": "Repeating an operation produces the same state."},
]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-md-book-assembler"
    assert {t["name"] for t in TOOL_SPEC} == {
        "assemble_book_manifest",
        "check_cross_chapter_links",
        "apply_glossary_links",
        "render_single_file_html_book",
    }


def test_assemble_book_manifest_and_duplicate_id() -> None:
    manifest = assemble_book_manifest(CHAPTERS, title="Systems Book", author="Team")
    assert manifest["chapter_count"] == 2
    assert manifest["total_reading_minutes"] >= 1
    assert manifest["chapters"][0]["number"] == 1

    with pytest.raises(ValueError, match="Duplicate chapter id"):
        assemble_book_manifest([{"id": "dup", "title": "A"}, {"id": "dup", "title": "B"}])


def test_check_cross_chapter_links_valid() -> None:
    res = check_cross_chapter_links(CHAPTERS, glossary_terms=GLOSSARY)
    assert res["valid"] is True
    assert res["links_checked"] == 2


def test_check_cross_chapter_links_detects_broken_and_unsafe() -> None:
    bad = [
        {"id": "ch1", "title": "One", "markdown": "[dead](missing.md) [bad](#nope) [xss](javascript:alert(1))"}
    ]
    res = check_cross_chapter_links(bad)
    assert res["valid"] is False
    assert len(res["broken_links"]) == 2
    assert len(res["unsafe_links"]) == 1


def test_apply_glossary_links_skips_code_and_headings() -> None:
    res = apply_glossary_links(CHAPTERS, GLOSSARY, once_per_chapter=True)
    assert res["total_links_added"] == 2
    ch1_md = res["chapters"][0]["markdown"]
    assert "[Idempotency](#glossary-idempotency)" in ch1_md
    assert "`Idempotency`" in ch1_md
    assert "# Glossary" in res["glossary_markdown"]


def test_render_single_file_html_book_zero_cdn_and_sepia() -> None:
    rendered = render_single_file_html_book(CHAPTERS, title="Field <Manual>", author="Docs", glossary=GLOSSARY, theme="sepia")
    doc = rendered["html"]
    assert "<!DOCTYPE html>" in doc
    assert "https://" not in doc
    assert "<script" not in doc
    assert "Field &lt;Manual&gt;" in doc
    assert 'id="glossary-idempotency"' in doc


def test_render_invalid_theme_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_single_file_html_book(CHAPTERS, theme="neon")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("assemble_book_manifest", {"chapters": CHAPTERS})
    assert out["chapter_count"] == 2
