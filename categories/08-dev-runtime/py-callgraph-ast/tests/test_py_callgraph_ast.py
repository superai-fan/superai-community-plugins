"""Tests for superai-py-callgraph-ast."""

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

_SAMPLE = """
def main():
    return step_a()

def step_a():
    return step_b()

def step_b():
    return step_a()

def fact(n):
    return 1 if n <= 1 else n * fact(n - 1)

def orphan_helper():
    return 42
"""


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-py-callgraph-ast"
    assert data["slug"] == "py-callgraph-ast"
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


def test_build_call_graph() -> None:
    res = handle_tool("build_call_graph", {"source": _SAMPLE})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    assert res["result"]["node_count"] == 5
    assert res["result"]["edge_count"] == 4


def test_detect_recursion_direct_and_mutual() -> None:
    res = handle_tool("detect_recursion", {"source": _SAMPLE})
    assert res["ok"] is True
    assert res["result"]["direct_recursion"] == ["fact"]
    assert len(res["result"]["mutual_recursion"]) == 1
    assert set(res["result"]["mutual_recursion"][0]) == {"step_a", "step_b"}


def test_find_uncalled_functions() -> None:
    res = handle_tool("find_uncalled_functions", {"source": _SAMPLE})
    assert res["ok"] is True
    names = [u["name"] for u in res["result"]["uncalled"]]
    assert "orphan_helper" in names
    assert "main" not in names


def test_trace_call_chain() -> None:
    res = handle_tool("trace_call_chain", {"source": _SAMPLE, "entry": "main"})
    assert res["ok"] is True
    assert res["result"]["reachable"] == ["step_a", "step_b"]


def test_class_method_self_calls() -> None:
    code = (
        "class Worker:\n"
        "    def run(self):\n"
        "        return self.helper()\n"
        "    def helper(self):\n"
        "        return 1\n"
    )
    res = handle_tool("build_call_graph", {"source": code})
    assert res["ok"] is True
    assert res["result"]["edges"] == [{"caller": "Worker.run", "callee": "Worker.helper"}]


def test_render_call_mermaid() -> None:
    res = handle_tool("render_call_mermaid", {"source": _SAMPLE})
    assert res["ok"] is True
    md = res["result"]["mermaid"]
    assert md.startswith("flowchart LR")
    assert "-->" in md
    assert "-.->" in md


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("build_call_graph", {"source": "def bad(:"})["ok"] is False
    assert handle_tool("trace_call_chain", {"source": _SAMPLE, "entry": "ghost"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": _SAMPLE})
    assert main(["--tool", "detect_recursion", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["direct_recursion"] == ["fact"]
    assert main(["--tool", "build_call_graph", "--args", "{bad"]) == 1
