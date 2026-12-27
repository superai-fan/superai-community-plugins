"""Tests for code-card-beautify."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR / "src"))

import code_card_beautify as mod  # noqa: E402

SAMPLE_PY = '''# greet helper
def greet(name):
    return "hello " + name  # 42
'''


def test_render_svg_card_valid_xml_and_chrome() -> None:
    res = mod.handle_tool("render_svg_card", {
        "code": SAMPLE_PY,
        "language": "python",
        "title": "greet.py",
        "theme": "dracula",
        "chrome": "macos",
        "padding": "spacious",
        "show_line_numbers": True,
    })
    assert res["ok"] is True
    svg = res["result"]["svg"]
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    assert res["result"]["lines"] == 3
    assert "#ff79c6" in svg  # keyword color in dracula
    assert "greet.py" in svg


def test_render_svg_card_minimal_and_escaped() -> None:
    res = mod.handle_tool("render_svg_card", {
        "code": "const ok = a < b && c > d;\n",
        "language": "javascript",
        "title": "cmp & check",
        "chrome": "minimal",
        "show_line_numbers": False,
        "theme": "paper",
    })
    assert res["ok"] is True
    svg = res["result"]["svg"]
    assert ET.fromstring(svg).tag.endswith("svg")
    assert "&lt;" in svg and "&amp;" in svg
    assert "#ff5f56" not in svg  # no macOS dots in minimal mode


def test_render_html_card_self_contained() -> None:
    res = mod.handle_tool("render_html_card", {
        "code": SAMPLE_PY,
        "language": "python",
        "title": "demo <1>",
        "theme": "ocean",
    })
    assert res["ok"] is True
    doc = res["result"]["html"]
    assert "demo &lt;1&gt;" in doc
    assert 'class="t-keyword"' in doc
    assert 'class="t-string"' in doc
    assert 'class="t-comment"' in doc
    assert "https://" not in doc


def test_list_presets() -> None:
    res = mod.handle_tool("list_presets", {})
    assert res["ok"] is True
    assert "midnight" in res["result"]["themes"]
    assert "macos" in res["result"]["chrome_styles"]
    assert "python" in res["result"]["languages"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("render_svg_card", {"code": "   "})["ok"] is False
    assert mod.handle_tool("render_svg_card", {"code": "x=1", "theme": "invalid"})["ok"] is False
    assert mod.handle_tool("render_html_card", {"code": "x=1", "chrome": "win95"})["ok"] is False
    assert mod.handle_tool("render_html_card", {"code": "x=1", "padding": "huge"})["ok"] is False


def test_cli_main_and_manifest(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-code-card-beautify"
    assert mod.main(["--tool", "list_presets", "--args", "{}"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and "sand" in out["result"]["themes"]

    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["slug"] == "code-card-beautify"
    assert manifest["category"] == "UI 增强"
