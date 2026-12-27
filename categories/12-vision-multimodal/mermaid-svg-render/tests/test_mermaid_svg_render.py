"""Tests for mermaid-svg-render."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import mermaid_svg_render as mod


def test_manifest_contract() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID == "superai-mermaid-svg-render"
    assert data["category"] == "视觉与多模态"
    assert data["execution_mode"] == "cloud_mcp"


def test_parse_flowchart_lr() -> None:
    src = "flowchart LR\nA[Input] -->|parse| B(Validate)\nB -.-> C{OK?}"
    res = mod.handle_tool("parse_mermaid", {"source": src})
    assert res["ok"] is True
    ast = res["result"]
    assert ast["kind"] == "flowchart"
    assert ast["direction"] == "LR"
    assert len(ast["nodes"]) == 3
    assert len(ast["edges"]) == 2
    assert ast["edges"][0]["label"] == "parse"


def test_render_flowchart_td_dark_theme() -> None:
    src = "flowchart TD\nA[Start] --> B[End]"
    res = mod.handle_tool("render_mermaid_svg", {"source": src, "theme": "dark"})
    assert res["ok"] is True
    svg = res["result"]["svg"]
    assert svg.startswith("<svg ") and "Start" in svg and "End" in svg
    assert "#0f172a" in svg


def test_parse_and_render_sequence() -> None:
    src = (
        "sequenceDiagram\n"
        "participant U as User\n"
        "participant S as Service\n"
        "U->>S: Request\n"
        "S-->>U: Response\n"
    )
    res = mod.handle_tool("render_mermaid_svg", {"source": src, "theme": "ocean"})
    assert res["ok"] is True
    svg = res["result"]["svg"]
    assert res["result"]["kind"] == "sequence"
    assert "User" in svg and "Service" in svg and "Request" in svg


def test_html_escaping_in_labels() -> None:
    src = "flowchart LR\nA[x < y & z] --> B[ok]"
    res = mod.handle_tool("render_mermaid_svg", {"source": src})
    assert res["ok"] is True
    assert "x &lt; y &amp; z" in res["result"]["svg"]


def test_error_cases() -> None:
    assert mod.handle_tool("parse_mermaid", {"source": ""})["ok"] is False
    assert mod.handle_tool("parse_mermaid", {"source": "pie\nA: 1"})["ok"] is False
    assert mod.handle_tool("render_mermaid_svg", {"source": "flowchart LR\nA-->B", "theme": "neon"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 2
    assert mod.main(["--tool", "parse_mermaid", "--args", json.dumps({"source": "flowchart LR\nA-->B"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
