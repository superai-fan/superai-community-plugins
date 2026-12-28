"""Unit tests for haiku-chain-renga plugin."""

from __future__ import annotations

import pytest

from src.haiku_chain_renga import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_acrostic_poem,
    export_anthology_html,
    handle_tool_call,
    scaffold_acrostic_prompts,
    validate_renga_chain,
)


def test_validate_renga_chain_cjk_valid() -> None:
    stanzas = [
        {"author": "Lin", "lines": ["春风吹又生", "明月松间照清泉", "石上水流声"]},
        {"author": "Mei", "lines": ["孤舟横渡野无人", "烟雨满江寒雁飞"]},
    ]
    res = validate_renga_chain(stanzas)
    assert res["valid"] is True
    assert res["unique_authors"] == 2
    assert res["stanza_checks"][0]["kind"] == "choku_575"
    assert res["stanza_checks"][1]["kind"] == "tsuku_77"


def test_validate_renga_detects_author_and_word_repeat() -> None:
    stanzas = [
        {"author": "Ava", "lines": ["Cold snow on the pine", "Quiet lantern fills the dusk", "Silver moon rises"]},
        {"author": "Ava", "lines": ["Bright moon hangs above the lake", "Cold waves brush the wooden pier"]},
    ]
    res = validate_renga_chain(stanzas, tolerance=1)
    codes = {i["code"] for i in res["issues"]}
    assert "consecutive_author" in codes
    assert "repeated_imagery" in codes


def test_check_acrostic_english_and_cjk() -> None:
    en = check_acrostic_poem(
        "SUN",
        ["Soft clouds drift", "Under blue skies", "Noon glows bright"],
    )
    assert en["is_valid_acrostic"] is True
    assert en["spelled"] == "SUN"

    zh = check_acrostic_poem("春天", ["春风十里暖", "天地入新诗"])
    assert zh["is_valid_acrostic"] is True


def test_check_acrostic_detects_mismatch() -> None:
    bad = check_acrostic_poem("CAT", ["Clouds drift", "Apples fall", "Stones rest"])
    assert bad["is_valid_acrostic"] is False
    assert bad["line_checks"][2]["ok"] is False


def test_scaffold_acrostic_prompts() -> None:
    res = scaffold_acrostic_prompts("STAR", theme="night sky")
    assert res["line_count"] == 4
    assert [s["starts_with"] for s in res["slots"]] == ["S", "T", "A", "R"]


def test_export_anthology_html_zero_cdn_and_escaped() -> None:
    stanzas = [{"author": "A <B>", "lines": ["One & two", "Three <four>"]}]
    out = export_anthology_html("Evening <Verse>", stanzas)
    assert out["zero_cdn"] is True
    assert "Evening &lt;Verse&gt;" in out["html"]
    assert "One &amp; two" in out["html"]
    assert "### Stanza 1" in out["markdown"]
    assert "cdn." not in out["html"]


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-haiku-chain-renga"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("scaffold_acrostic_prompts", {"target": "AI"})
    assert out["line_count"] == 2


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})
    with pytest.raises(ValueError, match="cannot be empty"):
        validate_renga_chain([])
    with pytest.raises(ValueError, match="at least one letter"):
        check_acrostic_poem("123", ["one"])
