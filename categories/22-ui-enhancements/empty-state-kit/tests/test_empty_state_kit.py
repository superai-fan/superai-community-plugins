"""Unit tests for superai-empty-state-kit."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_microcopy_tone,
    build_state_matrix,
    generate_state_copy,
    handle_tool_call,
    render_state_cards_html,
)
from src.empty_state_kit import SUPPORTED_STATES, main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-empty-state-kit"
    assert [t["name"] for t in TOOL_SPEC] == [
        "generate_state_copy",
        "build_state_matrix",
        "audit_microcopy_tone",
        "render_state_cards_html",
    ]


def test_generate_state_copy_bilingual_and_aria() -> None:
    res = generate_state_copy("rate_limited", resource="API calls", resource_zh="接口请求", tone="concise")
    assert res["severity"] == "warning"
    assert res["aria_live"] == "assertive"
    assert res["role"] == "alert"
    assert "api calls" in res["en"]["body"].lower()
    assert "接口请求" in res["zh"]["body"]


def test_generate_state_copy_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="Unsupported state"):
        generate_state_copy("explode")
    with pytest.raises(ValueError, match="Unsupported tone"):
        generate_state_copy("empty", tone="sarcastic")


def test_build_state_matrix_flat_and_nested() -> None:
    nested = build_state_matrix(resource="Reports", resource_zh="报表", layout="nested")
    assert nested["count"] == len(SUPPORTED_STATES)
    assert "empty" in nested["i18n"]["en"]
    assert "empty" in nested["i18n"]["zh"]

    flat = build_state_matrix(resource="Reports", states=["empty", "offline"], layout="flat")
    assert flat["count"] == 2
    assert "state.empty.title" in flat["i18n"]["en"]
    assert "state.offline.primary_cta" in flat["i18n"]["zh"]


def test_audit_microcopy_tone_healthy() -> None:
    good = generate_state_copy("empty", resource="Tasks")
    audit = audit_microcopy_tone(good["en"]["title"], good["en"]["body"], good["en"]["primary_cta"])
    assert audit["healthy"] is True
    assert audit["score"] == 100


def test_audit_microcopy_tone_flags_antipatterns() -> None:
    audit = audit_microcopy_tone(
        "FATAL SYSTEM ERROR",
        "You caused an unhandled exception and broke the request.",
        primary_cta="",
    )
    rules = {f["rule"] for f in audit["findings"]}
    assert audit["healthy"] is False
    assert {"blaming-language", "technical-jargon", "all-caps-shouting", "missing-cta"} <= rules


def test_render_state_cards_html_zero_cdn_and_escaped() -> None:
    res = render_state_cards_html(
        resource="<script>x</script>",
        resource_zh="文档",
        states=["empty", "retryable_error"],
        locale="bilingual",
    )
    markup = res["html"]
    assert res["card_count"] == 2
    assert "<script>x</script>" not in markup
    assert "&lt;script&gt;x&lt;/script&gt;" in markup
    assert "<svg " in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("generate_state_copy", {"state": "loading", "resource": "Files"})
    assert res["aria_live"] == "polite"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
