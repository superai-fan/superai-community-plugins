"""Unit tests for arch-c4-diagram plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.arch_c4_diagram import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    render_c4_mermaid,
    render_c4_svg,
    summarize_c4_inventory,
    validate_c4_model,
)

SAMPLE_MODEL = {
    "title": "Billing Platform <C4>",
    "boundaries": [{"id": "core", "name": "Core Platform"}],
    "elements": [
        {"id": "user", "name": "Customer", "kind": "person", "description": "Views invoices"},
        {"id": "api", "name": "API Gateway", "kind": "container", "tech": "Python", "boundary": "core", "description": "Routes calls"},
        {"id": "db", "name": "Ledger DB", "kind": "database", "tech": "PostgreSQL", "boundary": "core", "description": "Stores balances"},
    ],
    "relations": [
        {"from": "user", "to": "api", "label": "Calls", "protocol": "HTTPS"},
        {"from": "api", "to": "db", "label": "Reads/Writes", "protocol": "TLS"},
    ],
}


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-arch-c4-diagram"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_c4_model",
        "render_c4_mermaid",
        "render_c4_svg",
        "summarize_c4_inventory",
    }


def test_validate_c4_model_valid() -> None:
    res = validate_c4_model(SAMPLE_MODEL)
    assert res["valid"] is True
    assert res["element_count"] == 3
    assert res["orphan_elements"] == []


def test_validate_c4_model_detects_errors_and_cycles() -> None:
    bad = {
        "boundaries": [{"id": "b1", "parent": "b2"}, {"id": "b2", "parent": "b1"}],
        "elements": [
            {"id": "a", "name": "A", "kind": "container", "boundary": "missing"},
            {"id": "a", "name": "Dup", "kind": "invalid"},
            {"id": "lonely", "name": "Orphan", "kind": "system"},
        ],
        "relations": [{"from": "a", "to": "ghost", "label": ""}],
    }
    res = validate_c4_model(bad)
    assert res["valid"] is False
    codes = {e["code"] for e in res["errors"]}
    assert "DUPLICATE_ID" in codes
    assert "INVALID_KIND" in codes
    assert "UNKNOWN_BOUNDARY" in codes
    assert "BOUNDARY_CYCLE" in codes
    assert "DANGLING_TARGET" in codes
    assert "lonely" in res["orphan_elements"]


def test_render_c4_mermaid_output() -> None:
    out = render_c4_mermaid(SAMPLE_MODEL, direction="TD")
    md = out["mermaid"]
    assert md.startswith("flowchart TD")
    assert 'subgraph core["Core Platform"]' in md
    assert 'db[("Ledger DB (PostgreSQL)")]:::database' in md


def test_render_c4_svg_valid_xml_light_and_dark() -> None:
    light = render_c4_svg(SAMPLE_MODEL, theme="light")
    root = ET.fromstring(light["svg"])
    assert root.tag.endswith("svg")
    assert "Billing Platform &lt;C4&gt;" in light["svg"]

    dark = render_c4_svg(SAMPLE_MODEL, theme="dark")
    ET.fromstring(dark["svg"])
    assert "#0b1120" in dark["svg"]


def test_render_c4_svg_invalid_theme_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_c4_svg(SAMPLE_MODEL, theme="pastel")


def test_summarize_c4_inventory() -> None:
    out = summarize_c4_inventory(SAMPLE_MODEL)
    assert out["element_count"] == 3
    assert "| `api` | API Gateway |" in out["markdown"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("validate_c4_model", {"model": SAMPLE_MODEL})
    assert out["valid"] is True
