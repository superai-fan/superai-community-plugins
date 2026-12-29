"""Unit tests for svg-qr-frame-kit."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    list_frame_styles,
    main,
    make_sample_qr_matrix,
    render_qr_frame_svg,
    validate_qr_matrix,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-svg-qr-frame-kit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "render_qr_frame_svg",
        "validate_qr_matrix",
        "list_frame_styles",
        "make_sample_qr_matrix",
    }


def test_list_frame_styles_and_sample_matrix() -> None:
    styles = list_frame_styles()
    assert styles["count"] == 4
    sample = make_sample_qr_matrix(size=21, seed=7)
    assert sample["size"] == 21
    assert len(sample["matrix"]) == 21
    assert sample == make_sample_qr_matrix(size=21, seed=7)


def test_validate_qr_matrix_passes_and_warns() -> None:
    mat = make_sample_qr_matrix(size=21)["matrix"]
    ok = validate_qr_matrix(mat, quiet_zone=4, fg_color="#0f172a", bg_color="#ffffff")
    assert ok["valid"] is True
    assert ok["warnings"] == []
    bad = validate_qr_matrix(mat, quiet_zone=1, fg_color="#cbd5e1", bg_color="#ffffff")
    assert bad["valid"] is False
    assert len(bad["warnings"]) >= 2


def test_validate_qr_matrix_detects_inverted_polarity() -> None:
    mat = make_sample_qr_matrix(size=21)["matrix"]
    inv = validate_qr_matrix(mat, quiet_zone=4, fg_color="#ffffff", bg_color="#0f172a")
    assert any("Inverted QR polarity" in w for w in inv["warnings"])


def test_render_qr_frame_svg_all_styles_valid_xml() -> None:
    mat = make_sample_qr_matrix(size=21)["matrix"]
    for style in ("card", "badge_bottom", "badge_top", "minimal"):
        out = render_qr_frame_svg(mat, cta_text="扫码访问", style=style, rounded_modules=True)
        assert out["style"] == style
        assert "扫码访问" in out["svg"]
        assert "<script" not in out["svg"].lower()
        root = ET.fromstring(out["svg"])
        assert root.tag.endswith("svg")


def test_render_qr_frame_accepts_string_rows_and_escapes_cta() -> None:
    str_mat = ["10101", "01010", "10101", "01010", "10101"]
    out = render_qr_frame_svg(str_mat, cta_text="Scan & <Go>")
    assert "Scan &amp; &lt;Go&gt;" in out["svg"]
    ET.fromstring(out["svg"])


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("make_sample_qr_matrix", {"size": 21})
    assert res["size"] == 21
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "list_frame_styles", "--args", "{}"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["count"] == 4


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        validate_qr_matrix([])
    with pytest.raises(ValueError):
        validate_qr_matrix([[0, 1], [1]])
    with pytest.raises(ValueError):
        validate_qr_matrix([[0, 2], [1, 0]])
    with pytest.raises(ValueError):
        render_qr_frame_svg(make_sample_qr_matrix()["matrix"], style="banner")
    with pytest.raises(ValueError):
        make_sample_qr_matrix(size=5)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
