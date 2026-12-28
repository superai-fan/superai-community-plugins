import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_article_stats,
    extract_plain_text,
    handle_tool_call,
    render_reader_print_html,
    sanitize_article_html,
)
from src.html_clean_print import main

RAW_ARTICLE = """
<nav><a href="/home">Nav Menu</a></nav>
<script>alert(1)</script>
<div class="cookie-banner"><p>Accept cookies</p></div>
<article style="background:pink" onclick="bad()">
  <h1>Clean Architecture Notes</h1>
  <p style="color:red">Readable body text with <a href="https://example.com/ref">reference</a> and <a href="javascript:evil()">bad link</a>.</p>
  <pre><code>print("hello")</code></pre>
</article>
<aside>Sidebar promo</aside>
<footer>Copyright clutter</footer>
"""


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-html-clean-print"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "sanitize_article_html",
        "extract_article_stats",
        "render_reader_print_html",
        "extract_plain_text",
    }


def test_sanitize_article_html_strips_clutter():
    res = sanitize_article_html(RAW_ARTICLE)
    out = res["html"]
    assert "<script" not in out.lower()
    assert "<nav" not in out.lower()
    assert "<aside" not in out.lower()
    assert "<footer" not in out.lower()
    assert "Accept cookies" not in out
    assert "onclick" not in out
    assert "style=" not in out
    assert "javascript:" not in out
    assert "https://example.com/ref" in out
    assert "<h1>Clean Architecture Notes</h1>" in out
    assert res["dropped_blocks"] >= 4


def test_extract_plain_text():
    res = extract_plain_text(RAW_ARTICLE)
    txt = res["text"]
    assert "Clean Architecture Notes" in txt
    assert "Readable body text" in txt
    assert "Accept cookies" not in txt
    assert "<" not in txt


def test_extract_article_stats():
    res = extract_article_stats(RAW_ARTICLE, wpm=200)
    assert res["heading_count"] == 1
    assert res["code_block_count"] == 1
    assert res["link_count"] == 2
    assert res["reading_minutes"] >= 1


def test_render_reader_print_html_zero_cdn():
    res = render_reader_print_html(RAW_ARTICLE, title="Notes", byline="Author Name")
    out = res["html"]
    assert "<!DOCTYPE html>" in out
    assert "@media print" in out
    assert "break-inside:avoid" in out
    assert "Author Name" in out
    assert "min read" in out
    assert "cdn." not in out.lower()
    assert "<script" not in out.lower()


def test_render_reader_print_no_url_flag():
    res = render_reader_print_html("<p>Hi</p>", show_url_on_print=False)
    assert "::after" not in res["html"]


def test_handle_tool_call_and_errors():
    out = handle_tool_call("extract_plain_text", {"html": "<p>Hello</p>"})
    assert out["text"] == "Hello"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    with pytest.raises(ValueError, match="wpm must be positive"):
        extract_article_stats("<p>Hi</p>", wpm=0)


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "extract_article_stats",
        "--args",
        json.dumps({"html": RAW_ARTICLE}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["heading_count"] == 1
