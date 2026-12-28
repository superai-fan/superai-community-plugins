import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_meta_seo,
    extract_head_metadata,
    generate_meta_head_html,
    handle_tool_call,
    preview_social_cards,
)
from src.html_meta_seo_qa import main

GOOD_HTML = """
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Example Product Documentation Overview</title>
  <meta name="description" content="Explore clear API guides, quickstarts, and accessible component specifications built for engineering teams.">
  <link rel="canonical" href="https://example.com/docs">
  <meta property="og:type" content="website">
  <meta property="og:title" content="Example Docs">
  <meta property="og:description" content="Clean engineering documentation.">
  <meta property="og:url" content="https://example.com/docs">
  <meta property="og:image" content="https://example.com/og.png">
  <meta name="twitter:card" content="summary_large_image">
</head>
</html>
"""


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-html-meta-seo-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_head_metadata",
        "audit_meta_seo",
        "preview_social_cards",
        "generate_meta_head_html",
    }


def test_extract_head_metadata():
    meta = extract_head_metadata(GOOD_HTML)
    assert meta["lang"] == "en"
    assert meta["charset"] == "utf-8"
    assert meta["canonical"] == "https://example.com/docs"
    assert meta["og"]["og:image"] == "https://example.com/og.png"
    assert meta["twitter"]["twitter:card"] == "summary_large_image"


def test_audit_meta_seo_passes_clean_doc():
    res = audit_meta_seo(GOOD_HTML)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0
    assert res["summary"]["score"] == 100.0


def test_audit_meta_seo_catches_defects():
    bad = """
    <html><head>
      <meta name="viewport" content="width=device-width, user-scalable=no">
      <title>Short</title>
      <title>Dup</title>
      <meta name="description" content="Tiny">
      <link rel="canonical" href="/rel">
      <meta name="twitter:card" content="unknown_type">
      <meta name="robots" content="noindex">
    </head></html>
    """
    res = audit_meta_seo(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert "missing-charset" in rules
    assert "viewport-blocks-zoom" in rules
    assert "duplicate-title" in rules
    assert "title-too-short" in rules
    assert "description-too-short" in rules
    assert "canonical-not-https" in rules
    assert "invalid-twitter-card" in rules
    assert "robots-noindex" in rules
    assert res["summary"]["passed"] is False


def test_preview_social_cards_truncates():
    long_title = "A" * 80
    long_desc = "Word " * 40
    markup = f"<head><title>{long_title}</title><meta name='description' content='{long_desc}'></head>"
    prev = preview_social_cards(markup)
    assert prev["search_snippet"]["title_truncated"] is True
    assert prev["search_snippet"]["title"].endswith("…")
    assert prev["search_snippet"]["description_truncated"] is True
    assert prev["social_card"]["title_truncated"] is True


def test_generate_meta_head_html_roundtrip():
    gen = generate_meta_head_html(
        title="Example Developer Portal Home",
        description="Official portal covering API schemas, integration checklists, and zero-dependency UI utilities.",
        url="https://example.org/portal",
        image="https://example.org/card.png",
        site_name="Example",
    )
    audit = audit_meta_seo(f"<html lang='en'><head>{gen['html']}</head></html>")
    assert audit["summary"]["passed"] is True
    assert audit["summary"]["warnings"] == 0


def test_handle_tool_call_and_errors():
    out = handle_tool_call("extract_head_metadata", {"html": "<head><title>Hi</title></head>"})
    assert out["title"] == "Hi"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    with pytest.raises(ValueError, match="required"):
        generate_meta_head_html("", "desc", "https://example.com")


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "audit_meta_seo",
        "--args",
        json.dumps({"html": GOOD_HTML}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["summary"]["passed"] is True
