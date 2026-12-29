"""Tests for prompt-template-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import prompt_template_qa as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-prompt-template-qa"
    assert manifest["slug"] == "prompt-template-qa"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/prompt-template-qa"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_extract_variables_multi_syntax() -> None:
    res = mod.extract_variables("A={{a}} B={b} C=$c D=${d}")
    assert res["variables"] == ["a", "b", "c", "d"]
    assert res["mixed_syntax"] is True
    assert set(res["syntax_families"]) == {"mustache", "single_brace", "dollar", "dollar_braced"}


def test_check_brace_balance_catches_errors() -> None:
    ok = mod.check_brace_balance("Hello {{name}} with {x}!")
    assert ok["balanced"] is True

    bad = mod.check_brace_balance("Hello {{name} and }\n```python\nx = 1")
    assert bad["balanced"] is False
    codes = {e["code"] for e in bad["errors"]}
    assert {"unclosed_open_brace", "unmatched_close_brace", "unclosed_code_fence"} <= codes


def test_lint_template_clean_pass() -> None:
    tpl = "Summarize the article below.\n<doc>{{doc}}</doc>\nTarget tone: {{tone}}."
    res = mod.lint_template(tpl, declared_vars=["doc", "tone"], token_budget=500)
    assert res["verdict"] == "pass"
    assert res["score"] == 100


def test_lint_template_flags_parity_escaping_and_dups() -> None:
    tpl = (
        "Always return structured JSON output.\n"
        "Always return structured JSON output.\n"
        "Handle {{user_query}} and {extra_var}."
    )
    res = mod.lint_template(tpl, declared_vars=["user_query", "unused_var"], token_budget=100)
    assert res["verdict"] == "fail"
    codes = {i["code"] for i in res["issues"]}
    assert {
        "mixed_placeholder_syntax", "undeclared_variable",
        "unused_declared_variable", "unescaped_input_slot", "duplicate_instruction",
    } <= codes


def test_estimate_template_budget() -> None:
    est = mod.estimate_template_budget("Task: {{doc}}", sample_var_tokens={"doc": 300}, token_budget=200)
    assert est["within_budget"] is False
    assert est["projected_total_tokens"] > 300


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("check_brace_balance", {"template": "{a}"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("lint_template", {"template": "   "})["ok"] is False
    assert mod.handle_tool("estimate_template_budget", {"template": "x", "token_budget": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"template": "Hi {{name}}"})
    assert mod.main(["--tool", "extract_variables", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["variables"] == ["name"]
