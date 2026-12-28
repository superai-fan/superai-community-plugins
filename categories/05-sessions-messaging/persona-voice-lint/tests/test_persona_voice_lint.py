"""Tests for persona-voice-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import persona_voice_lint as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-persona-voice-lint"
    assert manifest["slug"] == "persona-voice-lint"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_measure_voice_metrics_formal_and_casual() -> None:
    formal = mod.measure_voice_metrics("Thank you for contacting support. We will confirm your request regarding the API.")
    casual = mod.measure_voice_metrics("Hey guys! We're gonna fix this AWESOME bug ASAP!!")
    assert formal["formality_ratio"] > casual["formality_ratio"]
    assert casual["contraction_count"] == 1
    assert casual["exclamation_count"] == 3
    assert "AWESOME" in casual["all_caps_words"]


def test_lint_persona_voice_enterprise_pass_and_fail() -> None:
    bad = mod.lint_persona_voice("OMG guys, we can't fix this NOW!!!", preset="enterprise")
    rules = {v["rule"] for v in bad["violations"]}
    assert bad["passed"] is False
    assert "prohibited_phrase" in rules
    assert "contractions_disallowed" in rules
    assert "too_many_exclamations" in rules
    assert "formality_too_low" in rules

    good = mod.lint_persona_voice("Thank you for your inquiry. We will verify the invoice and confirm shortly.", preset="enterprise")
    assert good["passed"] is True
    assert good["score"] == 100


def test_lint_mixed_zh_pronoun_register() -> None:
    res = mod.lint_persona_voice("您好，请核对您的账单信息，如果还有问题你可以随时反馈。", preset="enterprise")
    assert any(v["rule"] == "mixed_zh_pronoun_register" for v in res["violations"])


def test_check_multi_turn_consistency_detects_drift() -> None:
    drifting = [
        "Thank you for reaching out. We will assist you and confirm your account details.",
        "Hey yeah totally awesome dude!! Gonna fix it!!",
    ]
    res = mod.check_multi_turn_consistency(drifting, max_formality_spread=0.3)
    assert res["consistent"] is False
    assert any(f.startswith("formality_spread_high:") for f in res["drift_flags"])

    steady = [
        "Thank you for confirming the schedule. We will provide an update shortly.",
        "Please verify the updated configuration and confirm completion.",
    ]
    ok = mod.check_multi_turn_consistency(steady)
    assert ok["consistent"] is True


def test_list_voice_presets() -> None:
    out = mod.list_voice_presets()
    assert out["preset_count"] == 4
    assert {"enterprise", "developer", "friendly_support", "concise_ops"} == set(out["presets"].keys())


def test_render_voice_audit_report_markdown_and_json() -> None:
    audit = mod.lint_persona_voice("OMG!!", preset="enterprise")
    md = mod.render_voice_audit_report(audit, fmt="markdown", title="Brand Voice Check")
    assert "# Brand Voice Check" in md["rendered"]
    assert "## Violations" in md["rendered"]

    js = mod.render_voice_audit_report(audit, fmt="json")
    assert json.loads(js["rendered"])["passed"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("measure_voice_metrics", {"text": "  "})["ok"] is False
    assert mod.handle_tool("lint_persona_voice", {"text": "hi", "preset": "pirate"})["ok"] is False
    assert mod.handle_tool("check_multi_turn_consistency", {"responses": ["only one"]})["ok"] is False
    assert mod.handle_tool("render_voice_audit_report", {"audit": {}, "fmt": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "lint_persona_voice",
        "--args", json.dumps({"text": "Thank you, we will verify this shortly.", "preset": "enterprise"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["passed"] is True
