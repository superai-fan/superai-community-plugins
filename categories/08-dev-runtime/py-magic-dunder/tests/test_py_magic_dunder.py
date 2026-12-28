"""Tests for superai-py-magic-dunder."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-magic-dunder"
    assert data["slug"] == "py-magic-dunder"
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


def test_audit_dunder_contracts_detects_all_rules() -> None:
    source = (
        "class Broken:\n"
        "    def __eq__(self, other):\n"
        "        return True\n"
        "    def __str__(self):\n"
        "        return 'broken'\n"
        "    def __lt__(self, other):\n"
        "        return False\n"
        "    def __len__(self, extra):\n"
        "        return 0\n"
        "    def __del__(self):\n"
        "        pass\n"
        "class BadCtx:\n"
        "    def __enter__(self):\n"
        "        return self\n"
        "class BadExit:\n"
        "    def __enter__(self):\n"
        "        return self\n"
        "    def __exit__(self, exc_type):\n"
        "        return False\n"
    )
    res = handle_tool("audit_dunder_contracts", {"source": source})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"DM001", "DM002", "DM003", "DM004", "DM005", "DM006", "DM007"}.issubset(rules)


def test_audit_dunder_contracts_clean_scores_100() -> None:
    source = (
        "from functools import total_ordering\n"
        "@total_ordering\n"
        "class Token:\n"
        "    def __eq__(self, other):\n"
        "        return self is other\n"
        "    def __hash__(self):\n"
        "        return id(self)\n"
        "    def __lt__(self, other):\n"
        "        return id(self) < id(other)\n"
        "    def __repr__(self):\n"
        "        return 'Token()'\n"
        "    def __str__(self):\n"
        "        return 'Token'\n"
        "    def __enter__(self):\n"
        "        return self\n"
        "    def __exit__(self, exc_type, exc_val, exc_tb):\n"
        "        return False\n"
    )
    res = handle_tool("audit_dunder_contracts", {"source": source})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_extract_dunder_inventory() -> None:
    source = "class Box:\n    def __len__(self):\n        return 0\n    def __repr__(self):\n        return 'Box()'\n"
    res = handle_tool("extract_dunder_inventory", {"source": source})
    assert res["ok"] is True
    assert res["result"]["classes"][0]["dunders"] == ["__len__", "__repr__"]


def test_check_protocol_pairs() -> None:
    source = "class HalfAsync:\n    async def __aenter__(self):\n        return self\n"
    res = handle_tool("check_protocol_pairs", {"source": source})
    assert res["ok"] is True
    assert res["result"]["issue_count"] == 1
    assert res["result"]["findings"][0]["rule"] == "DM002"


def test_suggest_dunder_stubs() -> None:
    source = "class Item:\n    def __eq__(self, other):\n        return True\n"
    res = handle_tool("suggest_dunder_stubs", {"source": source})
    assert res["ok"] is True
    assert res["result"]["stub_count"] == 1
    assert "__hash__" in res["result"]["stubs"][0]["stub"]


def test_audit_dunder_batch() -> None:
    files = [
        {"path": "ok.py", "source": "class Good:\n    def __repr__(self):\n        return 'G'\n"},
        {"path": "bad.py", "source": "class Bad:\n    def __enter__(self):\n        return self\n"},
    ]
    res = handle_tool("audit_dunder_batch", {"files": files})
    assert res["ok"] is True
    assert res["result"]["ranked_files"][0]["path"] == "bad.py"


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_dunder_contracts", {"source": "class bad(:"})["ok"] is False
    assert handle_tool("audit_dunder_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "class Ok:\n    def __repr__(self):\n        return 'Ok'\n"})
    assert main(["--tool", "audit_dunder_contracts", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "audit_dunder_contracts", "--args", "{bad"]) == 1
