"""Unit tests for superai-css-grid-areas."""

from __future__ import annotations

import json

import pytest

from src.css_grid_areas import (
    PLUGIN_ID,
    compile_grid_areas,
    compile_responsive_grid,
    handle_tool_call,
    main,
    render_grid_preview_html,
    validate_grid_matrix,
)

DASH = """
header header header
sidebar main main
footer footer footer
"""


def test_compile_grid_areas_valid_layout() -> None:
    res = compile_grid_areas(DASH, container_class="app-shell", gap="16px")
    assert res["rows"] == 3
    assert res["columns"] == 3
    assert res["areas"] == ["header", "sidebar", "main", "footer"]
    assert "grid-template-areas:" in res["css"]
    assert ".app-shell > .main { grid-area: main; }" in res["css"]


def test_validate_catches_non_rectangular_l_shape() -> None:
    l_shape = "a a\na b"
    res = validate_grid_matrix(l_shape)
    assert res["valid"] is False
    assert any("not a solid rectangle" in e for e in res["errors"])


def test_validate_catches_ragged_rows_and_bad_identifier() -> None:
    ragged = "head head\nmain"
    assert validate_grid_matrix(ragged)["valid"] is False
    bad_name = "1bad 1bad"
    assert validate_grid_matrix(bad_name)["valid"] is False


def test_validate_allows_empty_dot_cells() -> None:
    sketch = "header header .\nsidebar main main"
    res = validate_grid_matrix(sketch)
    assert res["valid"] is True
    assert res["areas"] == ["header", "sidebar", "main"]


def test_compile_responsive_grid_mobile_first() -> None:
    res = compile_responsive_grid(DASH, breakpoint_px=900, container_class="shell")
    assert "@media (min-width: 900px)" in res["css"]
    assert "repeat(1, minmax(0, 1fr))" in res["css"]
    assert "repeat(3, minmax(0, 1fr))" in res["css"]


def test_render_grid_preview_html_zero_cdn() -> None:
    out = render_grid_preview_html(DASH, title="App <Grid>")
    doc = out["html"]
    assert "&lt;Grid&gt;" in doc
    assert "cdn." not in doc
    assert "<script" not in doc.lower()


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        compile_grid_areas("")
    with pytest.raises(ValueError):
        compile_grid_areas("a b\na a")
    with pytest.raises(ValueError):
        compile_responsive_grid(DASH, breakpoint_px=100)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("compile_grid_areas", {"sketch": DASH})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
