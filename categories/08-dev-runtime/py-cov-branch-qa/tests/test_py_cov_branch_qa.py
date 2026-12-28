"""Tests for superai-py-cov-branch-qa."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-cov-branch-qa"
    assert data["slug"] == "py-cov-branch-qa"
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


def test_enumerate_branches_all_kinds() -> None:
    source = (
        "def decide(x, y):\n"
        "    assert x is not None\n"
        "    if x > 0 and y > 0:\n"
        "        return 'pos' if x > y else 'eq'\n"
        "    elif x < 0:\n"
        "        while y > 0:\n"
        "            y -= 1\n"
        "    return 'zero'\n"
    )
    res = handle_tool("enumerate_branches", {"source": source})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    kinds = {d["kind"] for d in res["result"]["decisions"]}
    assert {"assert", "if", "elif", "while", "ternary"}.issubset(kinds)
    assert res["result"]["branch_outcomes"] == res["result"]["decision_count"] * 2


def test_generate_mcdc_vectors_compound_condition() -> None:
    source = "def allow(a, b, c):\n    if (a and b) or c:\n        return True\n    return False\n"
    res = handle_tool("generate_mcdc_vectors", {"source": source})
    assert res["ok"] is True
    dec = res["result"]["decisions"][0]
    assert dec["atom_count"] == 3
    assert set(dec["covered_atoms"]) == {"a", "b", "c"}
    assert 4 <= dec["vector_count"] <= 6


def test_generate_mcdc_vectors_truncated_for_many_atoms() -> None:
    source = "def many(a, b, c, d):\n    if a and b and c and d:\n        return 1\n    return 0\n"
    res = handle_tool("generate_mcdc_vectors", {"source": source, "max_atoms": 2})
    assert res["ok"] is True
    assert res["result"]["decisions"][0]["truncated"] is True


def test_detect_dead_branches() -> None:
    source = (
        "def dead(flag):\n"
        "    if True:\n"
        "        pass\n"
        "    if flag and False:\n"
        "        pass\n"
        "    if flag and not flag:\n"
        "        pass\n"
        "    if flag or not flag:\n"
        "        pass\n"
    )
    res = handle_tool("detect_dead_branches", {"source": source})
    assert res["ok"] is True
    assert res["result"]["dead_branch_count"] == 4
    verdicts = [d["verdict"] for d in res["result"]["dead_branches"]]
    assert verdicts == ["always_true", "always_false", "always_false", "always_true"]


def test_summarize_test_obligations() -> None:
    source = (
        "def tiny(x):\n"
        "    if x:\n"
        "        return 1\n"
        "    return 0\n"
        "def heavy(a, b, c, d):\n"
        "    if a and b and c:\n"
        "        return 1\n"
        "    if b or c or d:\n"
        "        return 2\n"
        "    return 0\n"
    )
    res = handle_tool("summarize_test_obligations", {"source": source})
    assert res["ok"] is True
    assert res["result"]["functions"][0]["function"] == "heavy"
    assert res["result"]["functions"][0]["priority"] == "high"
    assert res["result"]["functions"][1]["priority"] == "low"


def test_export_branch_checklist() -> None:
    source = "def check(ok):\n    if ok:\n        return 1\n    return 0\n"
    res = handle_tool("export_branch_checklist", {"source": source})
    assert res["ok"] is True
    assert "# Branch & MC/DC Test Checklist" in res["result"]["markdown"]
    assert "- [ ]" in res["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("enumerate_branches", {"source": "if (:"})["ok"] is False
    assert handle_tool("generate_mcdc_vectors", {"source": "x=1", "max_atoms": 20})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "def f(a, b):\n    if a and b:\n        return 1\n    return 0\n"})
    assert main(["--tool", "generate_mcdc_vectors", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["total_vectors"] >= 3
    assert main(["--tool", "enumerate_branches", "--args", "{bad"]) == 1
