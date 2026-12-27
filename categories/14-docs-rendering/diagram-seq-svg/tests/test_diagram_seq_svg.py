"""Unit tests for diagram-seq-svg plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.diagram_seq_svg import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    render_sequence_mermaid,
    render_sequence_svg,
    summarize_interactions,
    validate_sequence_spec,
)

SPEC = {
    "title": "Auth <Flow>",
    "actors": [
        {"id": "client", "label": "Client"},
        {"id": "api", "label": "API Gateway"},
        {"id": "db", "label": "Auth DB"},
    ],
    "steps": [
        {"type": "message", "from": "client", "to": "api", "label": "POST /login"},
        {"type": "message", "from": "api", "to": "api", "label": "Validate"},
        {"type": "alt", "label": "credentials ok"},
        {"type": "message", "from": "api", "to": "db", "label": "Lookup user"},
        {"type": "return", "from": "db", "to": "api", "label": "User row"},
        {"type": "else", "label": "invalid"},
        {"type": "note", "actor": "api", "label": "Audit failure"},
        {"type": "end"},
        {"type": "return", "from": "api", "to": "client", "label": "200 / 401"},
    ],
}


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-diagram-seq-svg"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_sequence_spec",
        "render_sequence_svg",
        "render_sequence_mermaid",
        "summarize_interactions",
    }


def test_validate_sequence_spec_clean() -> None:
    res = validate_sequence_spec(SPEC)
    assert res["valid"] is True
    assert res["error_count"] == 0


def test_validate_sequence_spec_errors() -> None:
    bad = {
        "actors": [{"id": "a"}, {"id": "a"}],
        "steps": [
            {"type": "message", "from": "a", "to": "ghost", "label": "hi"},
            {"type": "alt", "label": "open"},
            {"type": "else", "label": "ok"},
        ],
    }
    res = validate_sequence_spec(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert codes == {"duplicate_actor", "unknown_actor", "unclosed_frame"}


def test_render_sequence_svg_valid_and_escaped() -> None:
    out = render_sequence_svg(SPEC, theme="dark")
    root = ET.fromstring(out["svg"])
    assert root.tag.endswith("svg")
    assert "Auth &lt;Flow&gt;" in out["svg"]
    assert "ALT" in out["svg"]
    assert "<script" not in out["svg"].lower()


def test_render_sequence_svg_bad_theme() -> None:
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_sequence_svg(SPEC, theme="sepia")


def test_render_sequence_mermaid() -> None:
    out = render_sequence_mermaid(SPEC)
    assert "sequenceDiagram" in out["mermaid"]
    assert "client->>api: POST /login" in out["mermaid"]
    assert "db-->>api: User row" in out["mermaid"]
    assert "alt credentials ok" in out["mermaid"]


def test_summarize_interactions() -> None:
    res = summarize_interactions(SPEC)
    assert res["message_count"] == 5
    assert res["fan_out"]["api"] == 3
    assert res["by_kind"]["return"] == 2


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("summarize_interactions", {"spec": SPEC})
    assert res["actor_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
