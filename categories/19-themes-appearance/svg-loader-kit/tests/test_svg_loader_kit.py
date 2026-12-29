"""Unit tests for svg-loader-kit."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_loader_gallery,
    generate_progress_ring,
    generate_svg_loader,
    handle_tool_call,
    list_loader_presets,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-svg-loader-kit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_svg_loader",
        "generate_progress_ring",
        "list_loader_presets",
        "generate_loader_gallery",
    }


def test_list_loader_presets() -> None:
    res = list_loader_presets()
    assert res["count"] == 5
    kinds = {p["kind"] for p in res["presets"]}
    assert kinds == {"spinner", "dots", "ring", "bars", "pulse"}


def test_generate_svg_loader_all_kinds_and_reduced_motion() -> None:
    for kind in ("spinner", "dots", "ring", "bars", "pulse"):
        out = generate_svg_loader(kind=kind, size=40, color="#0ea5e9", label="Syncing")
        assert out["honors_reduced_motion"] is True
        assert "prefers-reduced-motion: reduce" in out["css"]
        assert 'role="status"' in out["svg"]
        assert "<title>Syncing</title>" in out["svg"]
        assert "<script" not in out["svg"].lower()
        root = ET.fromstring(out["svg"])
        assert root.tag.endswith("svg")


def test_generate_progress_ring_math_and_aria() -> None:
    full = generate_progress_ring(percent=100, size=64, stroke_width=6)
    assert full["dashoffset"] == 0.0
    assert 'aria-valuenow="100"' in full["svg"]
    half = generate_progress_ring(percent=50, size=64, stroke_width=6, show_label=False)
    assert abs(half["dashoffset"] - half["circumference"] / 2.0) < 0.05
    assert "<text" not in half["svg"]
    ET.fromstring(half["svg"])


def test_generate_loader_gallery_zero_cdn() -> None:
    gal = generate_loader_gallery(color="#6366f1", theme="dark")
    assert gal["count"] == 6
    assert "prefers-reduced-motion: reduce" in gal["html"]
    assert "cdn." not in gal["html"]
    assert "<script" not in gal["html"].lower()


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("generate_progress_ring", {"percent": 25})
    assert res["percent"] == 25.0
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "generate_svg_loader", "--args", '{"kind": "dots"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["kind"] == "dots"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_svg_loader(kind="orbit")
    with pytest.raises(ValueError):
        generate_svg_loader(color="not-hex")
    with pytest.raises(ValueError):
        generate_svg_loader(duration_ms=50)
    with pytest.raises(ValueError):
        generate_progress_ring(percent=120)
    with pytest.raises(ValueError):
        generate_progress_ring(stroke_width=40, size=64)
    with pytest.raises(ValueError):
        generate_loader_gallery(theme="neon")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_svg_loader_escapes_label() -> None:
    out = generate_svg_loader(kind="spinner", label='Load "A" & <B>')
    assert "&amp;" in out["svg"]
    assert "&lt;B&gt;" in out["svg"]
    ET.fromstring(out["svg"])
