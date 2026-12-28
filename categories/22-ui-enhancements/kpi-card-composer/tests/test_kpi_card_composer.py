"""Unit tests for superai-kpi-card-composer."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_sparkline_svg,
    compute_kpi_stats,
    handle_tool_call,
    render_kpi_card,
    render_kpi_dashboard,
)
from src.kpi_card_composer import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-kpi-card-composer"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compute_kpi_stats",
        "build_sparkline_svg",
        "render_kpi_card",
        "render_kpi_dashboard",
    ]


def test_compute_kpi_stats_polarity_and_target() -> None:
    rev = compute_kpi_stats("MRR", 120000, previous=100000, target=150000, history=[80, 90, 120])
    assert rev["delta_pct"] == 20.0
    assert rev["tone"] == "good"
    assert rev["attainment_pct"] == 80.0

    lat = compute_kpi_stats("Latency", 180, previous=240, target=150, polarity="lower_is_better")
    assert lat["direction"] == "down"
    assert lat["tone"] == "good"


@pytest.mark.parametrize("style", ["line", "area", "bar"])
def test_build_sparkline_svg_styles(style: str) -> None:
    res = build_sparkline_svg([10, 15, 12, 20], style=style, label="Users")
    assert "<svg " in res["svg"]
    assert res["min"] == 10.0
    assert res["max"] == 20.0


def test_render_kpi_card_zero_cdn_and_escaped() -> None:
    res = render_kpi_card(
        label="Signups <Weekly>",
        value=4200,
        previous=3500,
        target=5000,
        history=[3000, 3500, 3900, 4200],
        theme="dark",
    )
    markup = res["html"]
    assert "Signups &lt;Weekly&gt;" in markup
    assert 'role="progressbar"' in markup
    assert "<svg " in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_render_kpi_dashboard() -> None:
    res = render_kpi_dashboard(
        cards=[
            {"label": "ARR", "value": 1.4, "previous": 1.2, "prefix": "$", "unit": "M"},
            {"label": "Errors", "value": 0.2, "previous": 0.5, "unit": "%", "polarity": "lower_is_better"},
        ],
        title="Exec Overview",
        theme="light",
    )
    assert res["card_count"] == 2
    assert "Exec Overview" in res["html"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        build_sparkline_svg([])
    with pytest.raises(ValueError, match="theme"):
        render_kpi_card("X", 1, theme="neon")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_kpi_stats", {"label": "A", "value": 10, "previous": 5})
    assert res["delta_pct"] == 100.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
