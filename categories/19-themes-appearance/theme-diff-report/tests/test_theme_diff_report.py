"""Unit tests for superai-theme-diff-report."""

from __future__ import annotations

import json

import pytest

from src.theme_diff_report import (
    PLUGIN_ID,
    diff_theme_palettes,
    handle_tool_call,
    main,
    measure_color_shift,
    render_diff_html,
    render_diff_markdown,
)

BEFORE = {
    "same": "#0f172a",
    "link": "#1d4ed8",
    "muted": "#94a3b8",
    "old": "#666666",
}
AFTER = {
    "same": "#0f172a",
    "link": "#93c5fd",
    "muted": "#475569",
    "new": "#059669",
}


def test_measure_color_shift_identity_and_distance() -> None:
    zero = measure_color_shift("#2563eb", "#2563eb")
    assert zero["delta_e"] == 0.0
    assert zero["hue_delta_deg"] == 0.0

    shift = measure_color_shift("#000000", "#ffffff")
    assert shift["delta_e"] == pytest.approx(100.0, abs=0.5)
    assert shift["lightness_delta"] == pytest.approx(100.0, abs=0.5)


def test_diff_theme_palettes_classifies_all_statuses() -> None:
    diff = diff_theme_palettes(BEFORE, AFTER, reference_bg="#ffffff")
    by_tok = {row["token"]: row["status"] for row in diff["rows"]}
    assert by_tok["same"] == "unchanged"
    assert by_tok["link"] == "regressed"
    assert by_tok["muted"] == "improved"
    assert by_tok["old"] == "removed"
    assert by_tok["new"] == "added"
    assert diff["has_regressions"] is True


def test_render_diff_html_zero_cdn_zero_js() -> None:
    out = render_diff_html(BEFORE, AFTER, title="v1 -> <v2>")
    doc = out["html"]
    assert "&lt;v2&gt;" in doc
    assert "regressed" in doc
    assert "cdn." not in doc
    assert "<script" not in doc.lower()


def test_render_diff_markdown() -> None:
    md = render_diff_markdown(BEFORE, AFTER)
    assert "# Theme Token Diff" in md["markdown"]
    assert "regressed" in md["markdown"]
    assert md["has_regressions"] is True


def test_diff_shifted_status_when_both_pass() -> None:
    diff = diff_theme_palettes({"ink": "#0f172a"}, {"ink": "#1e293b"}, reference_bg="#ffffff")
    assert diff["rows"][0]["status"] == "shifted"
    assert diff["has_regressions"] is False


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        measure_color_shift("not-hex", "#ffffff")
    with pytest.raises(ValueError):
        diff_theme_palettes([], {})  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        diff_theme_palettes({}, {}, reference_bg="not-hex")


def test_short_hex_normalization() -> None:
    shift = measure_color_shift("#fff", "#ffffff")
    assert shift["delta_e"] == 0.0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("measure_color_shift", {"before": "#2563eb", "after": "#1d4ed8"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
