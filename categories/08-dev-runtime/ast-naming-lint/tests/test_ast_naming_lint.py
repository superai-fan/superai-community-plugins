"""Tests for superai-ast-naming-lint."""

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
    assert data["id"] == PLUGIN_ID == "superai-ast-naming-lint"
    assert data["slug"] == "ast-naming-lint"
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


def test_lint_naming_detects_all_rules() -> None:
    source = (
        "__all__ = ['ghost_fn', 'BadFunc', 'BadFunc']\n"
        "bad_const = 42\n"
        "class user_model:\n"
        "    def BadMethod(this, list, O):\n"
        "        l = 1\n"
        "        return list\n"
        "def BadFunc(badParam):\n"
        "    return badParam\n"
    )
    res = handle_tool("lint_naming", {"source": source})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"NM001", "NM002", "NM003", "NM004", "NM005", "NM006", "NM007"}.issubset(rules)


def test_lint_naming_clean_module_scores_100() -> None:
    source = (
        "__all__ = ['DEFAULT_LIMIT', 'ItemService', 'build_item']\n"
        "DEFAULT_LIMIT = 10\n"
        "class ItemService:\n"
        "    def fetch(self, item_id):\n"
        "        return item_id\n"
        "    @classmethod\n"
        "    def create(cls):\n"
        "        return cls()\n"
        "def build_item(name):\n"
        "    return {'name': name}\n"
    )
    res = handle_tool("lint_naming", {"source": source})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_lint_naming_batch_ranking() -> None:
    files = [
        {"path": "clean.py", "source": "def run_task():\n    return 1\n"},
        {"path": "messy.py", "source": "class bad_cls:\n    def Run(me, dict):\n        return dict\n"},
    ]
    res = handle_tool("lint_naming_batch", {"files": files})
    assert res["ok"] is True
    assert res["result"]["ranked_files"][0]["path"] == "messy.py"
    assert res["result"]["ranked_files"][0]["score"] < res["result"]["ranked_files"][1]["score"]


def test_find_builtin_shadows() -> None:
    source = "def sum(id, list):\n    type = 1\n    return type\n"
    res = handle_tool("find_builtin_shadows", {"source": source})
    assert res["ok"] is True
    names = {s["symbol"] for s in res["result"]["shadows"]}
    assert {"sum", "id", "list", "type"}.issubset(names)


def test_check_dunder_all() -> None:
    source = "__all__ = ['ok_fn', 'missing_fn', 'ok_fn']\ndef ok_fn():\n    return 1\n"
    res = handle_tool("check_dunder_all", {"source": source})
    assert res["ok"] is True
    assert res["result"]["has_dunder_all"] is True
    assert res["result"]["missing"] == ["missing_fn"]
    assert res["result"]["duplicates"] == ["ok_fn"]


def test_suggest_renames() -> None:
    source = "class order_item:\n    pass\ndef CalcTotal(unitPrice):\n    return unitPrice\n"
    res = handle_tool("suggest_renames", {"source": source})
    assert res["ok"] is True
    mapping = {s["current"]: s["suggested"] for s in res["result"]["suggestions"]}
    assert mapping["order_item"] == "OrderItem"
    assert mapping["CalcTotal"] == "calc_total"
    assert mapping["unitPrice"] == "unit_price"


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("lint_naming", {"source": "class broken(:"})["ok"] is False
    assert handle_tool("lint_naming_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "def ok_fn(val):\n    return val\n"})
    assert main(["--tool", "lint_naming", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "lint_naming", "--args", "{bad"]) == 1
