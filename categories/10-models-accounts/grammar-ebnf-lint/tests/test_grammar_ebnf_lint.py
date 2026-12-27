"""Tests for grammar-ebnf-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import grammar_ebnf_lint as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-grammar-ebnf-lint"
    assert manifest["slug"] == "grammar-ebnf-lint"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/grammar-ebnf-lint"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_lint_clean_grammar() -> None:
    g = 'root ::= "{" pair "}"\npair ::= key ":" val\nkey ::= "status" | "mode"\nval ::= "ok" | "fail"'
    res = mod.lint_grammar(g)
    assert res["valid"] is True
    assert res["rule_count"] == 4
    assert res["unreachable_rules"] == []


def test_lint_detects_undefined_unreachable_and_repeat_trap() -> None:
    g = (
        'root ::= item missing_ref\n'
        'item ::= ("a"*)*\n'
        'dead ::= "unused"\n'
        'dead ::= "dup"\n'
    )
    res = mod.lint_grammar(g)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"undefined_nonterminal", "unreachable_rule", "duplicate_rule", "unbounded_nested_repeat"} <= codes


def test_check_left_recursion_direct_and_indirect() -> None:
    g_direct = 'expr ::= expr "+" "1" | "1"'
    lr1 = mod.check_left_recursion(g_direct)
    assert lr1["has_left_recursion"] is True
    assert lr1["direct_rules"] == ["expr"]

    g_ind = 'a ::= b "x"\nb ::= a "y" | "z"'
    lr2 = mod.check_left_recursion(g_ind)
    assert lr2["has_left_recursion"] is True
    assert lr2["indirect_cycles"]


def test_parse_grammar_comments_and_multiline() -> None:
    g = (
        '# header comment\n'
        'root ::= "a"\n'
        '       | "b" // trailing comment\n'
    )
    parsed = mod.parse_grammar(g)
    assert parsed["rule_count"] == 1
    assert len(parsed["rules"]["root"]["alternatives"]) == 2
    assert parsed["syntax_errors"] == []


def test_generate_samples_reproducible() -> None:
    g = 'root ::= greeting " " target\ngreeting ::= "hi" | "hello"\ntarget ::= [a-c]+'
    s1 = mod.generate_samples(g, count=4, seed=7)
    s2 = mod.generate_samples(g, count=4, seed=7)
    assert s1 == s2
    assert len(s1["samples"]) == 4
    assert all(s.startswith(("hi ", "hello ")) for s in s1["samples"])


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("lint_grammar", {"grammar": 'root ::= "yes" | "no"'})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("generate_samples", {"grammar": "", "count": 2})["ok"] is False
    assert mod.handle_tool("generate_samples", {"grammar": 'r ::= "a"', "count": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"grammar": 'root ::= "ok"'})
    assert mod.main(["--tool", "lint_grammar", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
