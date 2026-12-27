"""Tests for superai-py-bool-simplifier."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-py-bool-simplifier"
    assert data["slug"] == "py-bool-simplifier"
    assert data["category"] == "开发与运行时"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.lower() for t in tags})
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(data["summary_en"]) <= 280
    assert 8 <= len(data["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_analyze_conditionals_detects_all_rules() -> None:
    source = (
        "def eval_item(item, p, q, r, s, t):\n"
        "    if item is not None:\n"
        "        if item.active == True:\n"
        "            if not (p or q):\n"
        "                if not (not r) and (s and t and s) or q:\n"
        "                    if not (p == q):\n"
        "                        return 1\n"
        "    return 0\n"
    )
    res = handle_tool("analyze_conditionals", {"source": source, "max_depth": 3, "max_terms": 4})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["summary"]["by_rule"].keys())
    assert {"BL001", "BL002", "BL003", "BL004", "BL005", "BL007", "BL008"}.issubset(rules)
    assert res["result"]["summary"]["max_nesting_depth"] == 5


def test_analyze_conditionals_guard_clause_rule() -> None:
    source = (
        "def process(user):\n"
        "    \"\"\"Docstring should be ignored.\"\"\"\n"
        "    if user.active:\n"
        "        if user.verified:\n"
        "            return 'ok'\n"
    )
    res = handle_tool("analyze_conditionals", {"source": source})
    assert res["ok"] is True
    assert "BL006" in res["result"]["summary"]["by_rule"]


def test_find_de_morgan_candidates() -> None:
    source = (
        "def f(a, b, c):\n"
        "    if not (a and b):\n"
        "        return 1\n"
        "    if not (b or c == 0):\n"
        "        return 2\n"
        "    return 3\n"
    )
    res = handle_tool("find_de_morgan_candidates", {"source": source})
    assert res["ok"] is True
    assert res["result"]["candidate_count"] == 2
    first, second = res["result"]["candidates"]
    assert first["simplified"] == "not a or not b"
    assert second["simplified"] == "not b and c != 0"


def test_suggest_guard_clauses() -> None:
    source = (
        "def gate(order):\n"
        "    if order.valid:\n"
        "        if order.paid:\n"
        "            return 'ship'\n"
        "    return 'hold'\n"
    )
    res = handle_tool("suggest_guard_clauses", {"source": source, "min_depth": 2})
    assert res["ok"] is True
    assert res["result"]["suggestion_count"] == 1
    sg = res["result"]["suggestions"][0]
    assert sg["function"] == "gate"
    assert sg["guard_condition"] == "if not order.valid: return"


def test_score_branch_complexity() -> None:
    source = (
        "def simple(x):\n"
        "    return x + 1\n"
        "def complex_fn(a, b, c, d):\n"
        "    if a and b:\n"
        "        if c or d:\n"
        "            if a != b:\n"
        "                if c != d:\n"
        "                    return 1\n"
        "    return 0\n"
    )
    res = handle_tool("score_branch_complexity", {"source": source})
    assert res["ok"] is True
    funcs = res["result"]["functions"]
    assert funcs[0]["function"] == "complex_fn"
    assert funcs[0]["risk_tier"] == "high"
    assert funcs[1]["function"] == "simple"
    assert funcs[1]["risk_tier"] == "low"


def test_simplify_expression_rewrites() -> None:
    r1 = handle_tool("simplify_expression", {"expression": "not (not flag)"})
    assert r1["ok"] is True
    assert r1["result"]["simplified"] == "flag"
    assert "double_negation" in r1["result"]["applied_rules"]

    r2 = handle_tool("simplify_expression", {"expression": "not (x in items)"})
    assert r2["ok"] is True
    assert r2["result"]["simplified"] == "x not in items"

    r3 = handle_tool("simplify_expression", {"expression": "is_ready == False"})
    assert r3["ok"] is True
    assert r3["result"]["simplified"] == "not is_ready"

    r4 = handle_tool("simplify_expression", {"expression": "flag_a and flag_b and flag_a"})
    assert r4["ok"] is True
    assert r4["result"]["simplified"] == "flag_a and flag_b"


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("analyze_conditionals", {"source": "if (:"})["ok"] is False
    assert handle_tool("analyze_conditionals", {"source": "x = 1", "max_depth": 0})["ok"] is False
    assert handle_tool("simplify_expression", {"expression": "   "})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"expression": "not (alpha or beta)"})
    assert main(["--tool", "simplify_expression", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["simplified"] == "not alpha and (not beta)"
    assert main(["--tool", "simplify_expression", "--args", "invalid"]) == 1
