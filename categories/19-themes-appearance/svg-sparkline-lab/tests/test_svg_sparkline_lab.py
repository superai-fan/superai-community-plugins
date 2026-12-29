"""Unit tests for superai-svg-sparkline-lab."""

from __future__ import annotations

import json

import pytest

from src.svg_sparkline_lab import (
    PLUGIN_ID,
    SPARKLINE_TYPES,
    compute_series_stats,
    handle_tool_call,
    list_sparkline_types,
    main,
    render_sparkline_grid_html,
    render_sparkline_svg,
)


def test_render_all_sparkline_types() -> None:
    vals = [10, 14, 12, 22, 19, 28]
    for kind in SPARKLINE_TYPES:
        res = render_sparkline_svg(vals, kind=kind, label="Latency", band_low=12, band_high=24)
        assert res["kind"] == kind
        assert res["svg"].startswith("<svg ")
        assert 'role="img"' in res["svg"]
        assert "<title>Latency:" in res["svg"]


def test_winloss_handles_positive_negative_zero() -> None:
    res = render_sparkline_svg([1, -1, 0, 2, -3], kind="winloss")
    assert "#16a34a" in res["svg"]
    assert "#dc2626" in res["svg"]


def test_compute_series_stats_up_down_flat() -> None:
    up = compute_series_stats([10, 20, 30])
    assert up["trend"] == "up"
    assert up["delta_pct"] == 200.0
    assert len(up["unicode_sparkline"]) == 3

    down = compute_series_stats([20, 10])
    assert down["trend"] == "down"

    flat = compute_series_stats([5, 5, 5])
    assert flat["trend"] == "flat"


def test_render_sparkline_grid_html_zero_cdn() -> None:
    out = render_sparkline_grid_html([
        {"label": "RPS <API>", "values": [100, 120, 115, 140], "kind": "area"},
        {"label": "Errors", "values": [4, 2, 3, 1], "kind": "bar", "color": "#dc2626"},
    ], title="Dash <1>")
    doc = out["html"]
    assert "&lt;API&gt;" in doc
    assert "&lt;1&gt;" in doc
    assert "cdn." not in doc
    assert "<script" not in doc.lower()


def test_list_sparkline_types() -> None:
    info = list_sparkline_types()
    assert len(info["types"]) == 5


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        render_sparkline_svg([5])
    with pytest.raises(ValueError):
        render_sparkline_svg([1, 2, 3], kind="pie")
    with pytest.raises(ValueError):
        render_sparkline_svg([1, 2, 3], width=10)
    with pytest.raises(ValueError):
        render_sparkline_grid_html([])


def test_show_dots_false_omits_circles() -> None:
    res = render_sparkline_svg([1, 4, 2, 8], kind="line", show_dots=False)
    assert "<circle" not in res["svg"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("compute_series_stats", {"values": [2, 4, 6, 8]})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
