"""Unit tests for superai-icon-svg-cleanup."""

from __future__ import annotations

import json

import pytest

from src.icon_svg_cleanup import (
    PLUGIN_ID,
    cleanup_svg,
    cleanup_svg_batch,
    handle_tool_call,
    inspect_svg_bloat,
    main,
    round_path_data,
)

BLOATED = (
    '<!-- Created by editor -->'
    '<svg viewBox="0 0 24 24" version="1.1" data-name="Layer 1">'
    "<title>Check</title>"
    "<metadata>editor-stuff</metadata>"
    "<script>x()</script>"
    "<g><g></g></g>"
    '<path d="M 1.23456 2.78901 L 10.0000 20.5000" opacity="1" onclick="bad()" />'
    "</svg>"
)


def test_cleanup_svg_strips_bloat_and_preserves_title() -> None:
    res = cleanup_svg(BLOATED, precision=2, strip_title=False)
    svg = res["svg"]
    assert "<!--" not in svg
    assert "<metadata" not in svg
    assert "<script" not in svg
    assert "onclick" not in svg
    assert "data-name" not in svg
    assert "opacity=" not in svg
    assert "<g" not in svg
    assert "<title>Check</title>" in svg
    assert "1.23" in svg and "2.79" in svg
    assert res["bytes_saved"] > 0
    assert res["has_viewbox"] is True


def test_cleanup_svg_strip_title_option() -> None:
    res = cleanup_svg(BLOATED, strip_title=True)
    assert "<title" not in res["svg"]


def test_round_path_data_precision() -> None:
    out = round_path_data("M 1.2345 2.0000 L -0.0001 9.8765", precision=2)
    assert out["d"] == "M 1.23 2 L 0 9.88"
    assert out["bytes_after"] < out["bytes_before"]


def test_cleanup_svg_batch_totals() -> None:
    res = cleanup_svg_batch({"a": BLOATED, "b": '<svg viewBox="0 0 24 24"><circle cx="12.1234" cy="12" r="5"/></svg>'})
    assert res["icon_count"] == 2
    assert res["total_bytes_after"] < res["total_bytes_before"]


def test_inspect_svg_bloat_counts() -> None:
    info = inspect_svg_bloat(BLOATED)
    assert info["comments"] == 1
    assert info["unsafe_tags"] == 1
    assert info["metadata_tags"] == 1
    assert info["empty_groups"] == 1
    assert info["editor_attrs"] >= 3


def test_invalid_inputs_and_dtd_rejected() -> None:
    with pytest.raises(ValueError):
        cleanup_svg('<!DOCTYPE svg><svg viewBox="0 0 24 24"></svg>')
    with pytest.raises(ValueError):
        cleanup_svg("<div></div>")
    with pytest.raises(ValueError):
        cleanup_svg("<svg/>", precision=9)
    with pytest.raises(ValueError):
        round_path_data("   ")
    with pytest.raises(ValueError):
        cleanup_svg_batch({})


def test_preserves_viewbox_flag_when_missing() -> None:
    res = cleanup_svg('<svg width="24" height="24"><path d="M0 0 L10 10"/></svg>')
    assert res["has_viewbox"] is False


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("cleanup_svg", {"svg": BLOATED, "precision": 1})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
