"""Tests for superai-py-comprehen-lint."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-comprehen-lint"
    assert data["slug"] == "py-comprehen-lint"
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


def test_lint_loops_detects_all_rules() -> None:
    source = (
        "def demo(items, grid):\n"
        "    out = []\n"
        "    for x in items:\n"
        "        if x > 0:\n"
        "            out.append(x * 2)\n"
        "    uniq = set()\n"
        "    for x in items:\n"
        "        uniq.add(x)\n"
        "    mapping = {}\n"
        "    for x in items:\n"
        "        mapping[x] = x + 1\n"
        "    total = 0\n"
        "    for x in items:\n"
        "        total += x\n"
        "    eager = sum([x for x in items])\n"
        "    deep = [c for r in grid for c in r for z in items]\n"
        "    for x in items:\n"
        "        if x == 9:\n"
        "            return True\n"
        "    return False\n"
    )
    res = handle_tool("lint_loops", {"source": source, "max_generators": 2})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"CL001", "CL002", "CL003", "CL004", "CL005", "CL006", "CL007"}.issubset(rules)


def test_lint_loops_clean_code_scores_100() -> None:
    source = (
        "def clean(items):\n"
        "    doubled = [x * 2 for x in items if x > 0]\n"
        "    return sum(x for x in doubled)\n"
    )
    res = handle_tool("lint_loops", {"source": source})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_lint_loops_batch_ranking() -> None:
    files = [
        {"path": "clean.py", "source": "x = sum(v for v in range(5))\n"},
        {"path": "messy.py", "source": "a = sum([v for v in range(5)])\nb = any([v > 2 for v in range(5)])\n"},
    ]
    res = handle_tool("lint_loops_batch", {"files": files})
    assert res["ok"] is True
    assert res["result"]["ranked_files"][0]["path"] == "messy.py"


def test_find_eager_allocations_join_and_reduction() -> None:
    source = (
        "text = ','.join([str(n) for n in nums])\n"
        "flag = any([n > 0 for n in nums])\n"
    )
    res = handle_tool("find_eager_allocations", {"source": source})
    assert res["ok"] is True
    assert res["result"]["eager_count"] == 2
    assert any("any(" in f["suggestion"] for f in res["result"]["findings"])


def test_suggest_refactors() -> None:
    source = "def f(seq):\n    acc = []\n    for v in seq:\n        acc.append(v + 1)\n    return acc\n"
    res = handle_tool("suggest_refactors", {"source": source})
    assert res["ok"] is True
    assert res["result"]["refactor_count"] == 1
    assert "acc = [v + 1 for v in seq]" in res["result"]["refactors"][0]["replacement"]


def test_score_pythonic_loops() -> None:
    r_clean = handle_tool("score_pythonic_loops", {"source": "x = [i for i in range(3)]\n"})
    assert r_clean["result"]["tier"] == "clean"
    r_bad = handle_tool(
        "score_pythonic_loops",
        {"source": "a=sum([i for i in x])\nb=all([i for i in x])\nc=max([i for i in x])\nd=min([i for i in x])\n"},
    )
    assert r_bad["result"]["tier"] == "needs_refactor"


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("lint_loops", {"source": "for (:"})["ok"] is False
    assert handle_tool("lint_loops", {"source": "x=1", "max_generators": 0})["ok"] is False
    assert handle_tool("lint_loops_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "s = sum([n for n in nums])\n"})
    assert main(["--tool", "find_eager_allocations", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["eager_count"] == 1
    assert main(["--tool", "lint_loops", "--args", "{bad"]) == 1
