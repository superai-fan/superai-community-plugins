"""Tests for superai-py-dead-branch."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-dead-branch"
    assert data["slug"] == "py-dead-branch"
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


def test_detect_dead_branches_all_rules() -> None:
    source = (
        "def demo(flag):\n"
        "    if 1 == 2:\n"
        "        return 'never'\n"
        "    if flag and not flag:\n"
        "        return 'contra'\n"
        "    if flag:\n"
        "        return 1\n"
        "    elif flag:\n"
        "        return 2\n"
        "    if flag:\n"
        "        pass\n"
        "    return 0\n"
        "    dead = 99\n"
    )
    res = handle_tool("detect_dead_branches", {"source": source})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"DB001", "DB002", "DB003", "DB004", "DB005"}.issubset(rules)


def test_detect_dead_branches_clean_scores_100() -> None:
    source = "def inc(val):\n    if val > 0:\n        return val + 1\n    return 0\n"
    res = handle_tool("detect_dead_branches", {"source": source})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_find_unreachable_stmts() -> None:
    source = "def f():\n    raise ValueError('stop')\n    x = 1\n    y = 2\n"
    res = handle_tool("find_unreachable_stmts", {"source": source})
    assert res["ok"] is True
    assert res["result"]["unreachable_count"] == 2


def test_fold_constants() -> None:
    source = "total = (2 + 3) * 4\nflag = 10 > 5\n"
    res = handle_tool("fold_constants", {"source": source})
    assert res["ok"] is True
    values = {item["expression"]: item["folded_value"] for item in res["result"]["items"]}
    assert values["(2 + 3) * 4"] == 20
    assert values["10 > 5"] is True


def test_detect_dead_batch_ranking() -> None:
    files = [
        {"path": "clean.py", "source": "def f(x):\n    return x\n"},
        {"path": "dead.py", "source": "def g():\n    return 1\n    x = 2\n"},
    ]
    res = handle_tool("detect_dead_batch", {"files": files})
    assert res["ok"] is True
    assert res["result"]["ranked_files"][0]["path"] == "dead.py"


def test_summarize_branch_health() -> None:
    res = handle_tool("summarize_branch_health", {"source": "def f():\n    return 1\n"})
    assert res["ok"] is True
    assert res["result"]["tier"] == "clean"
    assert res["result"]["unreachable_lines"] == 0


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("detect_dead_branches", {"source": "if (:"})["ok"] is False
    assert handle_tool("detect_dead_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "def ok(n):\n    return n + 1\n"})
    assert main(["--tool", "detect_dead_branches", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "detect_dead_branches", "--args", "{bad"]) == 1
