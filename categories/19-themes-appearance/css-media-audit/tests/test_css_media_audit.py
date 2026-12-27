"""Unit tests for css-media-audit."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_preference_media,
    check_motion_guards,
    extract_media_queries,
    generate_media_snippets,
    handle_tool_call,
    main,
)


COMPLETE_CSS = """
.btn { transition: transform 0.2s ease; }
@media (prefers-color-scheme: dark) {
  :root { color-scheme: dark; }
}
@media (prefers-reduced-motion: reduce) {
  .btn { transition-duration: 0.01ms !important; }
}
@media (prefers-contrast: more) {
  .btn { border-width: 2px; }
}
@media (forced-colors: active) {
  .btn { outline: 2px solid Highlight; }
}
"""

UNGUARDED_CSS = """
@keyframes pulse { from { opacity: 0.4; } to { opacity: 1; } }
.loader { animation: pulse 1s infinite; }
@media (min-width: 768px) {
  .loader { width: 48px; }
}
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-css-media-audit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_preference_media",
        "extract_media_queries",
        "check_motion_guards",
        "generate_media_snippets",
    }


def test_extract_media_queries_classifies_blocks() -> None:
    res = extract_media_queries(COMPLETE_CSS)
    assert res["total_media_blocks"] == 4
    assert res["category_counts"] == {
        "color_scheme": 1,
        "reduced_motion": 1,
        "contrast": 1,
        "forced_colors": 1,
    }


def test_check_motion_guards_detects_unguarded_and_guarded() -> None:
    bad = check_motion_guards(UNGUARDED_CSS)
    assert bad["has_motion"] is True
    assert bad["keyframes_count"] == 1
    assert bad["guarded"] is False
    good = check_motion_guards(COMPLETE_CSS)
    assert good["guarded"] is True
    assert good["resets_motion"] is True


def test_audit_preference_media_scores_complete_vs_unguarded() -> None:
    clean = audit_preference_media(COMPLETE_CSS)
    assert clean["passed"] is True
    assert clean["score"] == 100
    assert clean["missing_categories"] == []
    assert clean["suggested_css"] == ""

    bad = audit_preference_media(UNGUARDED_CSS)
    codes = {f["code"] for f in bad["findings"]}
    assert bad["passed"] is False
    assert "unguarded_motion" in codes
    assert "missing_color_scheme_media" in codes
    assert "missing_prefers_contrast" in codes
    assert "missing_forced_colors" in codes
    assert "@media (prefers-reduced-motion: reduce)" in bad["suggested_css"]


def test_audit_self_heals_with_generated_snippets() -> None:
    snippets = generate_media_snippets()
    assert snippets["count"] == 4
    res = audit_preference_media(UNGUARDED_CSS + "\n" + snippets["css"])
    assert res["passed"] is True
    assert res["score"] == 100


def test_ignores_commented_out_media_blocks() -> None:
    css = "/* @media (prefers-color-scheme: dark) {} */\n.a { color: #111; }"
    res = extract_media_queries(css)
    assert res["total_media_blocks"] == 0


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("generate_media_snippets", {"include": ["contrast", "forced_colors"]})
    assert res["count"] == 2
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_preference_media", "--args", json.dumps({"css": COMPLETE_CSS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["score"] == 100


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        extract_media_queries("   ")
    with pytest.raises(ValueError):
        extract_media_queries("@media (min-width: 600px) { .a { color: red;")
    with pytest.raises(ValueError):
        generate_media_snippets(include=[])
    with pytest.raises(ValueError):
        generate_media_snippets(include=["unknown"])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
