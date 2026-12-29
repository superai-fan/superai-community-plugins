"""Unit tests for svg-sankey-flow plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.svg_sankey_flow import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    render_sankey_markdown,
    render_sankey_svg,
    summarize_sankey_metrics,
    validate_sankey_flows,
)

LINKS = [
    {"source": "Organic", "target": "Landing", "value": 70},
    {"source": "Referral", "target": "Landing", "value": 30},
    {"source": "Landing", "target": "Signup", "value": 40},
    {"source": "Landing", "target": "Bounce", "value": 60},
]


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-svg-sankey-flow"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_sankey_flows",
        "render_sankey_svg",
        "summarize_sankey_metrics",
        "render_sankey_markdown",
    }


def test_validate_sankey_balanced() -> None:
    res = validate_sankey_flows(LINKS)
    assert res["valid"] is True
    assert res["imbalanced_nodes"] == []
    assert res["cycle_nodes"] == []


def test_validate_sankey_imbalance_and_cycle() -> None:
    imbal = [{"source": "A", "target": "B", "value": 10}, {"source": "B", "target": "C", "value": 4}]
    r1 = validate_sankey_flows(imbal)
    assert r1["imbalanced_nodes"] == ["B"]

    cyc = [{"source": "A", "target": "B", "value": 5}, {"source": "B", "target": "A", "value": 5}]
    r2 = validate_sankey_flows(cyc)
    assert r2["valid"] is False
    assert r2["cycle_nodes"] == ["A", "B"]


def test_render_sankey_svg_valid_and_escaped() -> None:
    out = render_sankey_svg(LINKS, title="Traffic <Flow>", unit="k", theme="dark")
    assert ET.fromstring(out["svg"]).tag.endswith("svg")
    assert "Traffic &lt;Flow&gt;" in out["svg"]
    assert "<path" in out["svg"]
    assert "<script" not in out["svg"].lower()


def test_summarize_sankey_metrics() -> None:
    s = summarize_sankey_metrics(LINKS)
    assert s["source_total"] == 100.0
    assert s["sink_total"] == 100.0
    assert s["sources"] == ["Organic", "Referral"]
    assert s["sinks"] == ["Signup", "Bounce"]


def test_render_sankey_markdown() -> None:
    rep = render_sankey_markdown(LINKS, title="Flow Table", unit="k")
    assert "# Flow Table" in rep["markdown"]
    assert "| Landing | Signup | 40k | 40.0% |" in rep["markdown"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        validate_sankey_flows([])
    with pytest.raises(ValueError, match="value must be > 0"):
        validate_sankey_flows([{"source": "A", "target": "B", "value": 0}])
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_sankey_svg(LINKS, theme="retro")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("summarize_sankey_metrics", {"links": LINKS})
    assert res["node_count"] == 5
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
