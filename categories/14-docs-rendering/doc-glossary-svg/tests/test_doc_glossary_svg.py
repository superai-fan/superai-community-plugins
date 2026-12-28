"""Unit tests for doc-glossary-svg plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.doc_glossary_svg import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_concept_layout,
    handle_tool_call,
    main,
    render_concept_map_mermaid,
    render_concept_map_svg,
    validate_concept_map,
)

CONCEPTS = [
    {"id": "api", "label": "API Gateway", "group": "core"},
    {"id": "tok", "label": "Access Token", "group": "auth"},
    {"id": "pol", "label": "RBAC Policy", "group": "auth"},
    {"id": "aud", "label": "Audit Log", "group": "ops"},
]

EDGES = [
    {"from": "api", "to": "tok", "relation": "verifies"},
    {"from": "tok", "to": "pol", "relation": "binds"},
    {"from": "api", "to": "aud", "relation": "emits"},
]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-doc-glossary-svg"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_concept_map",
        "compute_concept_layout",
        "render_concept_map_svg",
        "render_concept_map_mermaid",
    }


def test_validate_concept_map_clean_and_errors() -> None:
    ok = validate_concept_map(CONCEPTS, EDGES)
    assert ok["valid"] is True
    assert ok["group_count"] == 3
    assert ok["isolated_concepts"] == []

    bad = validate_concept_map(
        [{"id": "a", "label": "A"}, {"id": "a", "label": "Dup"}, {"id": "iso", "label": "Iso"}],
        [{"from": "a", "to": "ghost", "relation": ""}],
    )
    assert bad["valid"] is False
    codes = {e["code"] for e in bad["errors"]}
    assert "DUPLICATE_ID" in codes
    assert "DANGLING_TARGET" in codes
    assert "iso" in bad["isolated_concepts"]


def test_compute_concept_layout_layers() -> None:
    layout = compute_concept_layout(CONCEPTS, EDGES)
    by_id = {n["id"]: n for n in layout["nodes"]}
    assert by_id["api"]["layer"] == 0
    assert by_id["tok"]["layer"] == 1
    assert by_id["pol"]["layer"] == 2
    assert by_id["api"]["x"] < by_id["tok"]["x"] < by_id["pol"]["x"]


def test_render_concept_map_svg_light_and_dark() -> None:
    light = render_concept_map_svg(CONCEPTS, EDGES, title="Security <Map>", theme="light")
    root = ET.fromstring(light["svg"])
    assert root.tag.endswith("svg")
    assert "Security &lt;Map&gt;" in light["svg"]
    assert "verifies" in light["svg"]

    dark = render_concept_map_svg(CONCEPTS, EDGES, theme="dark")
    ET.fromstring(dark["svg"])
    assert "#0f172a" in dark["svg"]


def test_render_concept_map_mermaid() -> None:
    out = render_concept_map_mermaid(CONCEPTS, EDGES, direction="TD")
    md = out["mermaid"]
    assert md.startswith("flowchart TD")
    assert 'api -->|"verifies"| tok' in md
    assert ":::grp_auth" in md


def test_invalid_theme_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_concept_map_svg(CONCEPTS, EDGES, theme="pastel")


def test_empty_concepts_raises() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        validate_concept_map([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("render_concept_map_svg", {"concepts": CONCEPTS, "edges": EDGES})
    assert out["node_count"] == 4
