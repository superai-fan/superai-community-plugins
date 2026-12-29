"""Unit tests for superai-theme-css-minify."""

from __future__ import annotations

import json

import pytest

from src.theme_css_minify import (
    PLUGIN_ID,
    find_dead_rules,
    handle_tool_call,
    main,
    measure_css_savings,
    merge_duplicate_selectors,
    minify_css,
)

SAMPLE = """
/* Theme header comment */
:root {
  --brand: #2266ee;
  --unused-old: #aaaaaa;
  --keep-ext: #ffffff;
}
.btn {
  color: #ffffff;
  background: var(--brand);
  padding: 8px;
}
.empty { }
.btn {
  padding: 12px;
  border-radius: 6px;
}
"""


def test_minify_strips_comments_merges_and_prunes() -> None:
    res = minify_css(SAMPLE, merge_duplicates=True, prune_unused_vars=True, keep_prefixes=["--keep-"])
    css = res["css"]
    assert "/*" not in css
    assert ".empty" not in css
    assert "--unused-old" not in css
    assert "--keep-ext:#fff" in css
    assert "padding:12px" in css
    assert "padding:8px" not in css
    assert res["savings"]["raw_saved_bytes"] > 0


def test_merge_duplicate_selectors_reports_collapsed_props() -> None:
    merged = merge_duplicate_selectors(SAMPLE)
    assert merged["merged_blocks"] == 1
    assert merged["collapsed_properties"] == 1


def test_find_dead_rules_detects_empty_unused_and_duplicates() -> None:
    report = find_dead_rules(SAMPLE)
    assert report["empty_rules"] == [".empty"]
    assert ".btn" in report["duplicate_selectors"]
    assert "--unused-old" in report["unused_root_vars"]


def test_minify_nested_media_query() -> None:
    css = "@media (min-width: 768px) { .card { padding: 24px; color: #000000; } }"
    res = minify_css(css, shorten_hex=True)
    assert "@media (min-width: 768px){.card{padding:24px;color:#000}}" == res["css"]


def test_measure_css_savings_handles_gzip() -> None:
    stats = measure_css_savings("a { color: #ffffff; }\n" * 10, "a{color:#fff}" * 10)
    assert stats["raw_saved_pct"] > 30.0
    assert stats["gzip_bytes_after"] > 0


def test_invalid_css_raises_value_error() -> None:
    with pytest.raises(ValueError):
        minify_css("   ")
    with pytest.raises(ValueError):
        find_dead_rules("")
    with pytest.raises(ValueError):
        merge_duplicate_selectors("")


def test_shorten_hex_disabled_keeps_6_digits() -> None:
    res = minify_css(".a { color: #ffffff; }", shorten_hex=False)
    assert "#ffffff" in res["css"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("minify_css", {"css": SAMPLE, "prune_unused_vars": True})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("missing", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
