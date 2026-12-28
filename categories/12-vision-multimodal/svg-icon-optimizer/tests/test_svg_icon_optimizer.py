"""Tests for svg-icon-optimizer."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import svg_icon_optimizer as mod


def test_manifest_contract() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID == "superai-svg-icon-optimizer"
    assert data["category"] == "视觉与多模态"
    assert data["execution_mode"] == "cloud_mcp"


def test_strip_inline_script_and_handlers() -> None:
    dirty = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24">'
        "<!-- comment -->"
        "<script>/* inline */</script>"
        '<g><rect x="1.23456" y="2.34567" width="10" height="10" onclick="noop()" /></g>'
        '<a href="https://superai.fan"><circle cx="5" cy="5" r="2"/></a>'
        "</svg>"
    )
    res = mod.handle_tool("optimize_svg", {"svg": dirty, "precision": 1})
    assert res["ok"] is True
    out = res["result"]["svg"]
    assert "<script" not in out
    assert "onclick" not in out
    assert "https://superai.fan" not in out
    assert 'viewBox="0 0 24 24"' in out
    assert res["result"]["saved_bytes"] > 0
    assert res["result"]["stats"]["removed_tags"] == 1
    assert res["result"]["stats"]["removed_attrs"] == 1
    assert res["result"]["stats"]["removed_links"] == 1


def test_audit_svg_reports_issues() -> None:
    sample = (
        '<svg width="32" height="32">'
        "<title>Demo</title>"
        '<rect width="10" height="10" onload="noop()" />'
        "</svg>"
    )
    res = mod.handle_tool("audit_svg", {"svg": sample})
    assert res["ok"] is True
    assert res["result"]["safe"] is False
    assert "title" in res["result"]["unsafe_tags"]
    assert "onload" in res["result"]["event_handlers"]
    assert res["result"]["has_viewbox"] is False


def test_coordinate_rounding_and_viewbox_norm() -> None:
    raw = '<svg viewBox="0, 0,  24.000, 24.500"><path d="M 1.234 5.678 L 10.000 20.129"/></svg>'
    res = mod.optimize_svg(raw, precision=2)
    assert 'viewBox="0 0 24 24.5"' in res["svg"]
    assert "1.23" in res["svg"] and "5.68" in res["svg"] and "20.13" in res["svg"]


def test_reject_non_svg_and_dtd() -> None:
    assert mod.handle_tool("optimize_svg", {"svg": "<div>hello</div>"})["ok"] is False
    assert mod.handle_tool("optimize_svg", {"svg": '<!DOCTYPE svg><svg width="1" height="1"/>'})["ok"] is False
    assert mod.handle_tool("optimize_svg", {"svg": "<svg/>", "precision": 9})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_strip_empty_groups() -> None:
    raw = '<svg width="10" height="10"><g><g/></g><circle cx="5" cy="5" r="2"/></svg>'
    res = mod.optimize_svg(raw)
    assert "<g" not in res["svg"] and "<circle" in res["svg"]


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 2
    assert mod.main(["--tool", "audit_svg", "--args", json.dumps({"svg": '<svg viewBox="0 0 10 10"/>'})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["safe"] is True
