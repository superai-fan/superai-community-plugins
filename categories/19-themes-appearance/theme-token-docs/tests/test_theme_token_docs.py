"""Unit tests for theme-token-docs."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_token_docs_coverage,
    handle_tool_call,
    main,
    parse_dtcg_tokens,
    render_token_html,
    render_token_markdown,
)


SAMPLE_DTCG = {
    "color": {
        "$type": "color",
        "brand": {"$value": "#4f46e5", "$description": "Primary brand accent"},
        "surface": {"$value": "#ffffff", "$description": "Default card surface"},
    },
    "semantic": {
        "button-bg": {"$value": "{color.brand}", "$description": "Primary button fill"},
    },
    "spacing": {
        "$type": "dimension",
        "md": {"$value": "16px", "$description": "Standard gap"},
    },
    "radius": {
        "$type": "radius",
        "card": {"$value": "12px"},
    },
    "shadow": {
        "$type": "shadow",
        "card": {"$value": "0 4px 12px rgba(0, 0, 0, 0.12)"},
    },
}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-theme-token-docs"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_dtcg_tokens",
        "render_token_markdown",
        "render_token_html",
        "audit_token_docs_coverage",
    }


def test_parse_dtcg_tokens_inherits_type_and_resolves_alias() -> None:
    parsed = parse_dtcg_tokens(SAMPLE_DTCG)
    assert parsed["count"] == 6
    by_name = {t["name"]: t for t in parsed["tokens"]}
    btn = by_name["semantic.button-bg"]
    assert btn["resolved_value"] == "#4f46e5"
    assert btn["broken_alias"] is False
    assert btn["type"] == "color"
    assert by_name["color.brand"]["css_var"] == "--color-brand"


def test_parse_dtcg_tokens_flags_broken_and_cyclic_aliases() -> None:
    bad = {
        "a": {"$value": "{b}"},
        "b": {"$value": "{a}"},
        "c": {"$value": "{missing.token}"},
    }
    parsed = parse_dtcg_tokens(bad)
    broken = [t["name"] for t in parsed["tokens"] if t["broken_alias"]]
    assert set(broken) == {"a", "b", "c"}


def test_render_token_markdown_contains_bilingual_headers() -> None:
    out = render_token_markdown(SAMPLE_DTCG, title="Core Tokens")
    md = out["markdown"]
    assert "# Core Tokens" in md
    assert "颜色 / Color" in md
    assert "`color.brand`" in md
    assert "`{color.brand}`" in md


def test_render_token_html_zero_cdn_and_live_previews() -> None:
    out = render_token_html(SAMPLE_DTCG, title="Tokens <Spec>", theme="dark")
    doc = out["html"]
    assert "Tokens &lt;Spec&gt;" in doc
    assert "background:#4f46e5" in doc
    assert "border-radius:12px" in doc
    assert "box-shadow:0 4px 12px" in doc
    assert "cdn." not in doc
    assert "<script" not in doc.lower()


def test_audit_token_docs_coverage_scores_correctly() -> None:
    cov = audit_token_docs_coverage(SAMPLE_DTCG)
    assert cov["passed"] is True
    assert cov["total_tokens"] == 6
    assert cov["with_description"] == 4
    assert cov["broken_aliases"] == []
    bad_cov = audit_token_docs_coverage({"x": {"$value": "{nope}"}})
    assert bad_cov["passed"] is False
    assert bad_cov["broken_aliases"] == ["x"]


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_token_docs_coverage", {"tokens": SAMPLE_DTCG})
    assert res["passed"] is True
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "parse_dtcg_tokens", "--args", json.dumps({"tokens": SAMPLE_DTCG})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["count"] == 6


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        parse_dtcg_tokens({})
    with pytest.raises(ValueError):
        render_token_html(SAMPLE_DTCG, theme="sepia")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
