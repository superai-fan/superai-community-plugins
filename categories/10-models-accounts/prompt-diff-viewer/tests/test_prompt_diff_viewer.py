"""Tests for prompt-diff-viewer plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import prompt_diff_viewer as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-prompt-diff-viewer"
    assert manifest["slug"] == "prompt-diff-viewer"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/prompt-diff-viewer"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_diff_prompts_flags_guardrail_and_placeholder_drop() -> None:
    before = "You must never expose private data. Always reply in JSON. User: {user} Topic: {{topic}}"
    after = "Maybe reply nicely about {other}."
    res = mod.diff_prompts(before, after, name="sys")
    assert res["risk_level"] == "high"
    assert res["risk_score"] >= 50
    codes = {f["code"] for f in res["flags"]}
    assert "guardrail_dropped" in codes
    assert "placeholder_mismatch" in codes
    assert "tone_softened" in codes
    assert res["unified_diff"]


def test_diff_prompts_identical_is_low_risk() -> None:
    text = "You must verify inputs for {task}."
    res = mod.diff_prompts(text, text)
    assert res["risk_level"] == "low"
    assert res["risk_score"] == 0
    assert res["similarity"] == 1.0
    assert res["flags"] == []


def test_check_placeholders_detects_drift() -> None:
    res = mod.check_placeholders("Hi {name}, id={{uid}}", "Hi {name}, org={org}")
    assert res["parity_ok"] is False
    assert res["added"] == ["org"]
    assert res["removed"] == ["uid"]


def test_extract_constraints_bilingual() -> None:
    text = "严禁泄露隐私数据。必须输出 JSON 格式。Welcome!"
    res = mod.extract_constraints(text)
    assert res["guardrail_count"] == 1
    assert res["constraint_count"] == 1


def test_batch_diff_suite_and_markdown_render() -> None:
    suite = mod.batch_diff_suite([
        {"name": "p1", "before": "Be brief.", "after": "Be brief."},
        {"name": "p2", "before": "Never fabricate facts.", "after": "Answer creatively."},
    ])
    assert suite["pair_count"] == 2
    assert suite["risk_counts"]["low"] == 1
    md = mod.render_review_markdown(suite["results"][1])
    assert "### Dropped Guardrails" in md["markdown"]


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("check_placeholders", {"before": "{a}", "after": "{a}"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["result"]["parity_ok"] is True

    assert mod.handle_tool("batch_diff_suite", {"pairs": []})["ok"] is False
    assert mod.handle_tool("diff_prompts", {"before": 123, "after": "x"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"before": "Never leak keys.", "after": "Respond freely."})
    assert mod.main(["--tool", "diff_prompts", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["guardrails"]["dropped"]
