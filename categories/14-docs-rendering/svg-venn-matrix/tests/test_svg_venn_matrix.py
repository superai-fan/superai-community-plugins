"""Unit tests for svg-venn-matrix plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.svg_venn_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_venn_regions,
    handle_tool_call,
    main,
    render_feature_matrix_html,
    render_feature_matrix_svg,
    render_venn_svg,
)

SETS_2 = {"Alpha": ["a", "b", "c"], "Beta": ["b", "c", "d"]}
SETS_3 = {"Web": ["a", "b", "c"], "CLI": ["b", "c", "d"], "Mobile": ["c", "d", "e"]}
COLS = ["Basic", "Pro", "Enterprise"]
ROWS = [
    {"feature": "Offline Mode", "values": {"Basic": True, "Pro": True, "Enterprise": True}},
    {"feature": "Audit Export", "values": {"Basic": False, "Pro": "partial", "Enterprise": "yes"}},
]


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-svg-venn-matrix"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_venn_regions",
        "render_venn_svg",
        "render_feature_matrix_svg",
        "render_feature_matrix_html",
    }


def test_compute_venn_regions_2_and_3() -> None:
    r2 = compute_venn_regions(SETS_2)
    assert r2["counts"] == {"Alpha": 1, "Beta": 1, "Alpha&Beta": 2}
    assert r2["jaccard"] == 0.5

    r3 = compute_venn_regions(SETS_3)
    assert r3["counts"]["Web&CLI&Mobile"] == 1
    assert r3["union_count"] == 5


def test_render_venn_svg_2_and_3_valid_xml() -> None:
    out2 = render_venn_svg(SETS_2, title="A & B", theme="light")
    assert ET.fromstring(out2["svg"]).tag.endswith("svg")
    assert "A &amp; B" in out2["svg"]

    out3 = render_venn_svg(SETS_3, title="Platforms", theme="dark")
    assert ET.fromstring(out3["svg"]).tag.endswith("svg")
    assert out3["set_count"] == 3


def test_render_feature_matrix_svg() -> None:
    out = render_feature_matrix_svg(COLS, ROWS, title="Plans <2026>")
    assert ET.fromstring(out["svg"]).tag.endswith("svg")
    assert "Plans &lt;2026&gt;" in out["svg"]
    assert "✓" in out["svg"]
    assert "◐" in out["svg"]


def test_render_feature_matrix_html_accessible() -> None:
    out = render_feature_matrix_html(COLS, ROWS, title="Pricing Grid")
    assert 'aria-label="Pricing Grid"' in out["html"]
    assert 'scope="col"' in out["html"]
    assert 'scope="row"' in out["html"]
    assert "<script" not in out["html"].lower()


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="2 or 3"):
        compute_venn_regions({"Only": [1]})
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_venn_svg(SETS_2, theme="retro")
    with pytest.raises(ValueError, match="non-empty list"):
        render_feature_matrix_svg([], ROWS)


def test_empty_sets_and_custom_cell_text() -> None:
    empty = compute_venn_regions({"A": [], "B": []})
    assert empty["union_count"] == 0
    assert empty["jaccard"] == 1.0
    html_out = render_feature_matrix_html(
        ["Basic", "Pro"],
        [{"feature": "Retention", "values": {"Basic": "7d", "Pro": "90d"}}],
    )
    assert "7d" in html_out["html"]
    assert "90d" in html_out["html"]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_venn_regions", {"sets": SETS_2})
    assert res["union_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
