"""Tests for media-storyboarder."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import media_storyboarder as mod

_SAMPLE_SCRIPT = """# Opening
Wide shot of the studio desk at sunrise.
HOST: Welcome to the pure-Python visual toolkit demo.
# Feature Walkthrough
HOST: Next we inspect headers and render vector diagrams cleanly.
"""


def test_manifest_contract() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID == "superai-media-storyboarder"
    assert data["category"] == "视觉与多模态"
    assert data["execution_mode"] == "cloud_mcp"


def test_plan_storyboard_timing_and_framing() -> None:
    res = mod.handle_tool("plan_storyboard", {"script": _SAMPLE_SCRIPT, "aspect_ratio": "16:9", "wpm": 140})
    assert res["ok"] is True
    plan = res["result"]
    assert plan["shot_count"] == 3
    assert plan["total_duration_sec"] > 5.0
    assert plan["shots"][0]["framing"] == "wide"
    assert plan["shots"][1]["speaker"] == "HOST"
    assert plan["shots"][2]["timecode_start"] == plan["shots"][1]["timecode_end"]


def test_export_markdown_and_json() -> None:
    md = mod.handle_tool("export_storyboard", {"script": _SAMPLE_SCRIPT, "format": "markdown"})
    assert md["ok"] is True
    assert "| Shot | Scene |" in md["result"]["content"]
    assert "Opening" in md["result"]["content"]

    js = mod.export_storyboard(_SAMPLE_SCRIPT, fmt="json", aspect_ratio="9:16")
    parsed = json.loads(js["content"])
    assert parsed["aspect_ratio"] == "9:16"
    assert parsed["shot_count"] == 3


def test_export_svg_grid() -> None:
    res = mod.handle_tool("export_storyboard", {"script": _SAMPLE_SCRIPT, "format": "svg", "aspect_ratio": "4:3"})
    assert res["ok"] is True
    svg = res["result"]["content"]
    assert svg.startswith("<svg ") and "S01" in svg and "S03" in svg and "4:3" in svg


def test_cjk_script_duration() -> None:
    res = mod.plan_storyboard("场景1：开场\n旁白：欢迎体验纯标准库分镜规划工具。")
    assert res["shot_count"] == 1
    assert res["shots"][0]["duration_sec"] >= 2.0


def test_error_handling() -> None:
    assert mod.handle_tool("plan_storyboard", {"script": ""})["ok"] is False
    assert mod.handle_tool("plan_storyboard", {"script": "# Empty Scene"})["ok"] is False
    assert mod.handle_tool("plan_storyboard", {"script": "Hello", "aspect_ratio": "21:9"})["ok"] is False
    assert mod.handle_tool("export_storyboard", {"script": "Hello", "format": "pdf"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 2
    assert mod.main(["--tool", "plan_storyboard", "--args", json.dumps({"script": "HOST: Hi."})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
