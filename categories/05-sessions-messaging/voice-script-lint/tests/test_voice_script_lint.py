"""Tests for superai-voice-script-lint."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-voice-script-lint"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/voice-script-lint")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_estimate_script_duration_excludes_cues() -> None:
    script = "[SLIDE 1] " + " ".join(["hello"] * 145) + " [PAUSE]"
    res = handle_tool("estimate_script_duration", {"script": script, "words_per_min": 145})["result"]
    assert res["word_count"] == 145
    assert res["visual_cue_count"] == 1
    assert res["pause_cue_count"] == 1
    assert 61.0 <= res["duration_sec"] <= 62.0


def test_flag_long_breath_sentences() -> None:
    long_sent = " ".join(["word"] * 35) + "."
    short_sent = "Keep it crisp."
    res = handle_tool("flag_long_breath_sentences", {"script": f"{short_sent} {long_sent}", "max_words": 26})["result"]
    assert res["sentence_count"] == 2
    assert res["flagged_count"] == 1


def test_audit_jargon_and_fillers() -> None:
    script = "Basically, we use K8S, GRPC, RBAC, and TLS for our API, actually kind of simple."
    res = handle_tool("audit_jargon_and_fillers", {"script": script, "jargon_terms": ["simple"]})["result"]
    assert "GRPC" in res["acronym_counts"]
    assert res["filler_density_pct"] > 0
    assert res["clarity_status"] == "review_wording"


def test_check_visual_callout_cadence() -> None:
    dense = "[SLIDE 1] Welcome everyone. [DEMO] Let us run the query. [CHART] Latency dropped."
    res = handle_tool("check_visual_callout_cadence", {"script": dense, "target_max_gap_sec": 30})["result"]
    assert res["cue_count"] == 3
    assert res["cadence_status"] == "balanced"

    sparse = " ".join(["spoken"] * 150)
    res2 = handle_tool("check_visual_callout_cadence", {"script": sparse, "target_max_gap_sec": 30})["result"]
    assert res2["cadence_status"] == "missing_cues"


def test_bilingual_zh_duration() -> None:
    script = "[画面] 大家好，今天我们一起回顾本季度的性能优化成果与下一步计划。"
    res = handle_tool("estimate_script_duration", {"script": script})["result"]
    assert res["cjk_char_count"] >= 20
    assert res["duration_sec"] > 5


def test_render_script_lint_report_formats() -> None:
    script = "[SLIDE 1] Welcome to our quick demo of the new pipeline."
    md = handle_tool("render_script_lint_report", {"script": script, "format": "markdown"})
    assert md["ok"] is True
    assert "# Voice Script Lint Report" in md["result"]["markdown"]

    js = handle_tool("render_script_lint_report", {"script": script, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("estimate_script_duration", {"script": ""})["ok"] is False
    assert handle_tool("render_script_lint_report", {"script": "hi", "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "estimate_script_duration", "--args", json.dumps({"script": "Hello world team."})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["word_count"] == 3
