"""Unit tests for release-blog-draft plugin."""

from __future__ import annotations

import json

import pytest

from src.release_blog_draft import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_release_blog,
    build_social_thread,
    handle_tool_call,
    main,
    render_release_blog_html,
    score_release_draft,
)

RELEASE = {
    "product": "WidgetKit",
    "version": "2.0.0",
    "date": "2026-12-26",
    "docs_url": "https://docs.example.com/widgetkit-2",
    "highlights": ["3x faster indexing", "Dark mode <themes>"],
    "added": ["Batch export API"],
    "changed": ["Smarter cache defaults"],
    "fixed": ["Edge-case UTF-8 truncation"],
    "breaking": ["Removed legacy v1 flags"],
    "migration_note": "Update CLI flags to v2 equivalents.",
}


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-release-blog-draft"
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_release_blog",
        "build_social_thread",
        "render_release_blog_html",
        "score_release_draft",
    }


def test_build_release_blog_languages() -> None:
    bi = build_release_blog(RELEASE, language="bilingual")
    assert "Highlights / 核心亮点" in bi["markdown"]
    assert bi["has_breaking"] is True
    assert "Update CLI flags" in bi["markdown"]

    zh = build_release_blog(RELEASE, language="zh")
    assert "版本发布说明" in zh["markdown"]


def test_build_social_thread_respects_char_limit() -> None:
    thread = build_social_thread(RELEASE, max_chars=90, language="en")
    assert thread["post_count"] >= 4
    assert all(len(p) <= 90 for p in thread["posts"])

    zh_t = build_social_thread(RELEASE, max_chars=120, language="zh")
    assert zh_t["posts"][0].startswith("[1/")


def test_render_release_blog_html_zero_cdn_and_escaped() -> None:
    out = render_release_blog_html(RELEASE)
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "<script" not in doc
    assert "Dark mode &lt;themes&gt;" in doc
    assert "https://docs.example.com/widgetkit-2" in doc


def test_score_release_draft_complete_and_gaps() -> None:
    ok = score_release_draft(RELEASE)
    assert ok["score"] == 100
    assert ok["grade"] == "A"

    poor = score_release_draft({"product": "Demo", "breaking": ["Dropped API"]})
    assert poor["score"] < 50
    assert any("migration_note" in g for g in poor["gaps"])


def test_invalid_language_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported language"):
        build_release_blog(RELEASE, language="es")


def test_invalid_max_chars_raises() -> None:
    with pytest.raises(ValueError, match="at least 60"):
        build_social_thread(RELEASE, max_chars=20)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("score_release_draft", {"release": RELEASE})
    assert out["grade"] == "A"
