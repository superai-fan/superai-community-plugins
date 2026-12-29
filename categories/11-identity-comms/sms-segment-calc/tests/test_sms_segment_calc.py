"""Tests for sms-segment-calc plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sms_segment_calc as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sms-segment-calc"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_gsm7_single_and_ext_escape() -> None:
    simple = mod.analyze_sms_segments("A" * 160)
    assert simple["encoding"] == "GSM-7"
    assert simple["segments"] == 1
    assert simple["remaining_units"] == 0

    with_ext = mod.analyze_sms_segments("A" * 159 + "€")
    assert with_ext["encoding"] == "GSM-7"
    assert with_ext["code_units"] == 161
    assert with_ext["ext_escape_count"] == 1
    assert with_ext["segments"] == 2


def test_ucs2_and_emoji_surrogate_pair() -> None:
    smart = mod.analyze_sms_segments("It\u2019s ready!")
    assert smart["encoding"] == "UCS-2"
    assert smart["segments"] == 1

    emoji = mod.analyze_sms_segments("Hi \U0001f680")
    assert emoji["encoding"] == "UCS-2"
    assert emoji["code_units"] == 5


def test_find_ucs2_triggers() -> None:
    res = mod.find_ucs2_triggers("Price: \u20ac10 \u2014 it\u2019s live")
    assert res["forces_ucs2"] is True
    assert res["ext_escape_count"] == 1
    assert res["ucs2_trigger_count"] == 2


def test_suggest_gsm7_transliteration_saves_segments() -> None:
    msg = "It\u2019s a great update\u2014please review the summary by noon today. " + ("x" * 30)
    res = mod.suggest_gsm7_transliteration(msg)
    assert res["original_encoding"] == "UCS-2"
    assert res["optimized_encoding"] == "GSM-7"
    assert res["original_segments"] == 2
    assert res["optimized_segments"] == 1
    assert res["segments_saved"] == 1


def test_estimate_sms_campaign_cost() -> None:
    msg = "It\u2019s ready!" + ("x" * 80)
    cost = mod.estimate_sms_campaign_cost(msg, recipients=1000, cost_per_segment=0.01)
    assert cost["segments_per_message"] == 2
    assert cost["total_cost"] == 20.0
    assert cost["optimized_total_cost"] == 10.0
    assert cost["potential_savings"] == 10.0


def test_render_sms_report_markdown_and_errors() -> None:
    md = mod.render_sms_report_markdown("Hello world!", recipients=500, title="SMS Check")
    assert "# SMS Check" in md["content"]
    assert "`GSM-7`" in md["content"]
    assert mod.handle_tool("estimate_sms_campaign_cost", {"text": "hi", "recipients": 0})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "analyze_sms_segments", "--args", json.dumps({"text": "Hello!"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["encoding"] == "GSM-7"
