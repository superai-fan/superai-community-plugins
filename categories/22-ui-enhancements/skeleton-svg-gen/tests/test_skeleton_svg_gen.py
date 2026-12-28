"""Unit tests for superai-skeleton-svg-gen."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compose_custom_skeleton,
    generate_skeleton_css,
    generate_skeleton_svg,
    handle_tool_call,
    render_skeleton_preview_html,
)
from src.skeleton_svg_gen import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-skeleton-svg-gen"
    assert [t["name"] for t in TOOL_SPEC] == [
        "generate_skeleton_svg",
        "generate_skeleton_css",
        "compose_custom_skeleton",
        "render_skeleton_preview_html",
    ]


@pytest.mark.parametrize("preset", ["card", "table", "feed", "profile", "article"])
def test_generate_skeleton_svg_presets(preset: str) -> None:
    res = generate_skeleton_svg(preset=preset, theme="light", width=360, height=220)
    assert res["shape_count"] > 0
    assert res["reduced_motion_safe"] is True
    assert 'role="status"' in res["svg"]
    assert "prefers-reduced-motion:reduce" in res["svg"]
    assert "<script" not in res["svg"]


def test_generate_skeleton_svg_errors() -> None:
    with pytest.raises(ValueError, match="Unsupported preset"):
        generate_skeleton_svg(preset="carousel")
    with pytest.raises(ValueError, match="Unsupported theme"):
        generate_skeleton_svg(theme="sepia")


def test_generate_skeleton_css() -> None:
    res = generate_skeleton_css(theme="dark", prefix="ui-sk", duration_sec=2.0)
    assert ".ui-sk {" in res["css"]
    assert "prefers-reduced-motion: reduce" in res["css"]
    assert "2.00s" in res["css"]


def test_compose_custom_skeleton() -> None:
    blocks = [
        {"type": "circle", "cx": 30, "cy": 30, "r": 20},
        {"type": "rect", "x": 64, "y": 14, "width": 160, "height": 14},
        {"type": "line_stack", "x": 64, "y": 38, "width": 180, "lines": 3},
    ]
    res = compose_custom_skeleton(width=280, height=120, blocks=blocks, theme="dark")
    assert res["shape_count"] == 5
    assert "<circle " in res["svg"]
    with pytest.raises(ValueError, match="Unsupported block type"):
        compose_custom_skeleton(width=100, height=100, blocks=[{"type": "polygon"}])


def test_render_skeleton_preview_html_zero_cdn() -> None:
    res = render_skeleton_preview_html(presets=["card", "profile"], theme="light")
    assert res["preset_count"] == 2
    assert "<svg " in res["html"]
    assert "https://" not in res["html"]
    assert "http://" not in res["html"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("generate_skeleton_svg", {"preset": "article"})
    assert res["preset"] == "article"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
