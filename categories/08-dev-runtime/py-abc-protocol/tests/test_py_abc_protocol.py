"""Tests for superai-py-abc-protocol."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-abc-protocol"
    assert data["slug"] == "py-abc-protocol"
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


def test_audit_abc_hierarchy_detects_all_rules() -> None:
    source = (
        "from abc import ABC, abstractmethod\n"
        "from typing import override\n"
        "class Store(ABC):\n"
        "    @abstractmethod\n"
        "    def load(self, key): ...\n"
        "    @abstractmethod\n"
        "    def save(self, key, val): ...\n"
        "class OrphanAbs:\n"
        "    @abstractmethod\n"
        "    def ping(self): ...\n"
        "class BadStore(Store):\n"
        "    async def load(self, key, extra_req):\n"
        "        return key\n"
        "    @override\n"
        "    def ghost(self):\n"
        "        return None\n"
        "class DropStore(Store):\n"
        "    def load(self):\n"
        "        return 1\n"
        "    def save(self, key, val):\n"
        "        return True\n"
    )
    res = handle_tool("audit_abc_hierarchy", {"source": source})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"AB001", "AB002", "AB003", "AB004", "AB005", "AB006"}.issubset(rules)


def test_audit_abc_hierarchy_clean_passes() -> None:
    source = (
        "from abc import ABC, abstractmethod\n"
        "from typing import override\n"
        "class Runner(ABC):\n"
        "    @abstractmethod\n"
        "    def execute_step(self, item): ...\n"
        "class GoodRunner(Runner):\n"
        "    @override\n"
        "    def execute_step(self, item, timeout=5):\n"
        "        return item\n"
    )
    res = handle_tool("audit_abc_hierarchy", {"source": source})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_extract_class_hierarchy() -> None:
    source = (
        "from abc import ABC, abstractmethod\n"
        "class Base(ABC):\n    @abstractmethod\n    def go(self): ...\n"
        "class Sub(Base):\n    def go(self): return 1\n"
    )
    res = handle_tool("extract_class_hierarchy", {"source": source})
    assert res["ok"] is True
    assert res["result"]["class_count"] == 2
    assert res["result"]["classes"][0]["is_abc"] is True
    assert res["result"]["classes"][1]["bases"] == ["Base"]


def test_check_subclass_completeness() -> None:
    source = (
        "from abc import ABC, abstractmethod\n"
        "class Base(ABC):\n    @abstractmethod\n    def go(self): ...\n"
        "class Incomplete(Base):\n    pass\n"
    )
    res = handle_tool("check_subclass_completeness", {"source": source})
    assert res["ok"] is True
    assert res["result"]["issue_count"] == 1
    assert res["result"]["findings"][0]["rule"] == "AB001"


def test_check_liskov_overrides() -> None:
    source = (
        "class Base:\n    def send(self, msg): return msg\n"
        "class Sub(Base):\n    def send(self, msg, retry): return msg\n"
    )
    res = handle_tool("check_liskov_overrides", {"source": source})
    assert res["ok"] is True
    assert res["result"]["issue_count"] == 1
    assert res["result"]["findings"][0]["rule"] == "AB003"


def test_audit_abc_batch() -> None:
    files = [
        {"path": "ok.py", "source": "class Base:\n    pass\n"},
        {"path": "bad.py", "source": "from abc import ABC, abstractmethod\nclass A(ABC):\n    @abstractmethod\n    def f(self): ...\nclass B(A):\n    pass\n"},
    ]
    res = handle_tool("audit_abc_batch", {"files": files})
    assert res["ok"] is True
    assert res["result"]["ranked_files"][0]["path"] == "bad.py"


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_abc_hierarchy", {"source": "class bad(:"})["ok"] is False
    assert handle_tool("audit_abc_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "class Plain:\n    pass\n"})
    assert main(["--tool", "audit_abc_hierarchy", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "audit_abc_hierarchy", "--args", "{bad"]) == 1
