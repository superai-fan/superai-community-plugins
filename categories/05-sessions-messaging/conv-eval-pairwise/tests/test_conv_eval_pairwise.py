"""Tests for superai-conv-eval-pairwise."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-conv-eval-pairwise"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/conv-eval-pairwise")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_grade_response_pair_format_and_constraints() -> None:
    res = handle_tool(
        "grade_response_pair",
        {
            "prompt": "List retries guidance in bullets",
            "response_left": "- Use backoff\n- Cap retries at 3",
            "response_right": "Just retry forever without limits.",
            "required_terms": ["backoff", "retries"],
            "forbidden_terms": ["forever"],
            "required_format": "bullets",
        },
    )["result"]
    assert res["winner"] == "left"
    assert res["left"]["format_score"] == 100.0
    assert res["right"]["forbidden_hits"] == 1


def test_grade_response_pair_json_format() -> None:
    res = handle_tool(
        "grade_response_pair",
        {
            "response_left": "Not json output at all",
            "response_right": '```json\n{"status": "ok"}\n```',
            "required_format": "json",
        },
    )["result"]
    assert res["winner"] == "right"
    assert res["right"]["format_score"] == 100.0


def test_detect_position_flips() -> None:
    comps = [
        {"id": "Q1", "first_winner": "left", "swapped_winner": "left"},
        {"id": "Q2", "first_winner": "left", "swapped_winner": "right"},
        {"id": "Q3", "first_winner": "tie", "swapped_winner": "tie"},
    ]
    res = handle_tool("detect_position_flips", {"comparisons": comps})["result"]
    assert res["flip_count"] == 1
    assert res["consistent_count"] == 2
    assert res["flips"][0]["id"] == "Q2"


def test_audit_verbosity_bias() -> None:
    records = [
        {"response_left": "short answer", "response_right": "much longer detailed verbose answer here", "winner": "right"},
        {"response_left": "very long exhaustive explanation with many words", "response_right": "tiny", "winner": "left"},
        {"response_left": "brief", "response_right": "extended multi word reply here", "winner": "right"},
        {"response_left": "expanded answer covering extra tokens", "response_right": "ok", "winner": "left"},
    ]
    res = handle_tool("audit_verbosity_bias", {"records": records})["result"]
    assert res["longer_win_rate"] == 1.0
    assert res["bias_status"] == "high_verbosity_bias"


def test_compute_win_rate_table() -> None:
    matches = [
        {"model_left": "alpha", "model_right": "beta", "winner": "alpha"},
        {"model_left": "alpha", "model_right": "gamma", "winner": "tie"},
        {"model_left": "beta", "model_right": "gamma", "winner": "right"},
    ]
    res = handle_tool("compute_win_rate_table", {"matches": matches})["result"]
    assert res["model_count"] == 3
    assert res["leader"] in {"alpha", "gamma"}
    rates = {r["model"]: r["win_rate"] for r in res["table"]}
    assert rates["alpha"] == 0.75
    assert rates["gamma"] == 0.75
    assert rates["beta"] == 0.0


def test_render_pairwise_report_formats() -> None:
    matches = [
        {"model_left": "alpha", "model_right": "beta", "winner": "left", "response_left": "a b c d e", "response_right": "x"},
    ]
    comps = [{"id": "Q1", "first_winner": "left", "swapped_winner": "left"}]
    md = handle_tool("render_pairwise_report", {"matches": matches, "comparisons": comps, "format": "markdown"})
    assert md["ok"] is True
    assert "# Pairwise Conversation Eval Report" in md["result"]["markdown"]
    assert "Position Consistency" in md["result"]["markdown"]

    js = handle_tool("render_pairwise_report", {"matches": matches, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("detect_position_flips", {"comparisons": []})["ok"] is False
    assert handle_tool("compute_win_rate_table", {"matches": [{"model_left": "a", "model_right": "b", "winner": "invalid"}]})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "compute_win_rate_table", "--args", json.dumps({"matches": [{"model_left": "m1", "model_right": "m2", "winner": "left"}]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["leader"] == "m1"
