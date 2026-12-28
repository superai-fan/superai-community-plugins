"""Tests for superai-py-coroutine-ast."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-coroutine-ast"
    assert data["slug"] == "py-coroutine-ast"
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


def test_audit_generators_detects_all_rules() -> None:
    source = (
        "def sync_gen(items, ctx):\n"
        "    for item in items:\n"
        "        yield item\n"
        "    try:\n"
        "        yield 1\n"
        "    finally:\n"
        "        pass\n"
        "    with ctx:\n"
        "        yield 2\n"
        "    raise StopIteration()\n"
        "async def async_gen():\n"
        "    yield 1\n"
        "def wrong_caller():\n"
        "    for val in async_gen():\n"
        "        print(val)\n"
    )
    res = handle_tool("audit_generators", {"source": source})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"CG001", "CG002", "CG003", "CG005", "CG006"}.issubset(rules)


def test_audit_generators_clean_scores_100() -> None:
    source = (
        "def stream(items):\n"
        "    yield from items\n"
        "async def astream(items):\n"
        "    for item in items:\n"
        "        yield item\n"
        "async def consume(items):\n"
        "    async for val in astream(items):\n"
        "        print(val)\n"
    )
    res = handle_tool("audit_generators", {"source": source})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_extract_generator_inventory() -> None:
    source = (
        "def g1(xs):\n    yield from xs\n"
        "async def g2():\n    yield 1\n"
        "def normal():\n    return 1\n"
    )
    res = handle_tool("extract_generator_inventory", {"source": source})
    assert res["ok"] is True
    assert res["result"]["generator_count"] == 2
    assert res["result"]["async_generator_count"] == 1


def test_check_async_gen_usage() -> None:
    source = "async def aget():\n    yield 1\ndef bad():\n    for x in aget():\n        pass\n"
    res = handle_tool("check_async_gen_usage", {"source": source})
    assert res["ok"] is True
    assert res["result"]["issue_count"] == 1
    assert res["result"]["findings"][0]["rule"] == "CG005"


def test_summarize_lifecycle_risk() -> None:
    res = handle_tool("summarize_lifecycle_risk", {"source": "def g():\n    yield 1\n    raise StopIteration\n"})
    assert res["ok"] is True
    assert res["result"]["generator_count"] == 1
    assert res["result"]["by_rule"]["CG001"] == 1


def test_audit_generators_batch() -> None:
    files = [
        {"path": "clean.py", "source": "def g(xs):\n    yield from xs\n"},
        {"path": "bad.py", "source": "def h():\n    yield 1\n    raise StopIteration\n"},
    ]
    res = handle_tool("audit_generators_batch", {"files": files})
    assert res["ok"] is True
    assert res["result"]["ranked_files"][0]["path"] == "bad.py"


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_generators", {"source": "def bad(:"})["ok"] is False
    assert handle_tool("audit_generators_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "def ok(xs):\n    yield from xs\n"})
    assert main(["--tool", "audit_generators", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "audit_generators", "--args", "{bad"]) == 1
