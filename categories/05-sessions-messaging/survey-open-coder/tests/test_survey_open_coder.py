"""Tests for superai-survey-open-coder."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_and_exports() -> None:
    manifest = json.loads((Path(__file__).resolve().parent.parent / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-survey-open-coder"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/survey-open-coder")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_tag_responses_bilingual_and_coverage() -> None:
    codebook = {"perf": ["slow", "latency", "卡顿"], "pricing": ["price", "expensive", "太贵"], "docs": ["docs", "文档"]}
    responses = [
        {"id": "1", "text": "Dashboard is slow and expensive."},
        {"id": "2", "text": "加载有点卡顿，而且文档不够清楚。"},
        {"id": "3", "text": "Everything is fine."},
    ]
    res = handle_tool("tag_responses", {"responses": responses, "codebook": codebook})["result"]
    assert res["tagged_count"] == 2
    assert res["untagged_count"] == 1
    assert res["code_frequencies"]["perf"] == 2
    assert set(res["items"][0]["codes"]) == {"perf", "pricing"}


def test_tag_responses_regex_mode() -> None:
    res = handle_tool(
        "tag_responses",
        {"responses": ["Error code 502 on save", "Clean run"], "codebook": {"http5xx": [r"\b5\d\d\b"]}, "use_regex": True},
    )["result"]
    assert res["tagged_count"] == 1
    assert res["items"][0]["codes"] == ["http5xx"]


def test_compute_cooccurrence_matrix() -> None:
    tag_lists = [["perf", "pricing"], ["perf", "pricing"], ["perf", "docs"], ["docs"]]
    res = handle_tool("compute_cooccurrence_matrix", {"tag_lists": tag_lists})["result"]
    assert res["matrix"]["perf"]["pricing"] == 2
    assert res["top_pairs"][0] == {"code_left": "perf", "code_right": "pricing", "count": 2}


def test_check_thematic_saturation() -> None:
    codebook = {"perf": ["slow"], "pricing": ["price"], "docs": ["docs"]}
    responses = ["slow", "price", "slow", "price", "slow", "price"]
    res = handle_tool("check_thematic_saturation", {"responses": responses, "codebook": codebook, "window_size": 2, "stable_windows": 2})["result"]
    assert res["saturated"] is True
    assert res["saturated_at_window"] == 3
    assert res["total_discovered_codes"] == 2


def test_compute_intercoder_kappa() -> None:
    c1 = ["perf", "perf", "ui", "ui", "price", "price", "docs", "docs", "perf", "ui"]
    c2 = ["perf", "perf", "ui", "ui", "price", "docs", "docs", "docs", "perf", "ui"]
    res = handle_tool("compute_intercoder_kappa", {"coder_one": c1, "coder_two": c2})["result"]
    assert res["percent_agreement"] == 0.9
    assert res["kappa"] > 0.8
    assert res["interpretation"] == "almost_perfect"
    assert len(res["disagreements"]) == 1


def test_render_codebook_report_formats() -> None:
    codebook = {"perf": ["slow"], "ui": ["confusing"]}
    responses = ["slow and confusing", "very slow"]
    md = handle_tool("render_codebook_report", {"responses": responses, "codebook": codebook, "format": "markdown"})
    assert md["ok"] is True
    assert "# Open-Ended Survey Coding Report" in md["result"]["markdown"]
    assert "Top Co-Occurring Themes" in md["result"]["markdown"]

    js = handle_tool("render_codebook_report", {"responses": responses, "codebook": codebook, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("tag_responses", {"responses": [], "codebook": {"x": ["a"]}})["ok"] is False
    assert handle_tool("compute_intercoder_kappa", {"coder_one": ["a"], "coder_two": ["a", "b"]})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "compute_intercoder_kappa", "--args", json.dumps({"coder_one": ["x", "y"], "coder_two": ["x", "y"]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["kappa"] == 1.0
