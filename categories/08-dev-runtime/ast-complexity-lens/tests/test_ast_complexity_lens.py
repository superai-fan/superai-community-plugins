"""Tests for ast-complexity-lens plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ast_complexity_lens as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ast-complexity-lens"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_analyze_source_simple_function() -> None:
    src = "def add(a: int, b: int) -> int:\n    return a + b\n"
    res = mod.handle_tool("analyze_source", {"source": src, "filename": "math_util.py"})
    assert res["ok"] is True
    assert res["plugin_id"] == mod.PLUGIN_ID
    assert res["tool"] == "analyze_source"
    summary = res["result"]["summary"]
    assert summary["function_count"] == 1
    assert summary["max_complexity"] == 1
    assert summary["max_nesting"] == 0
    assert summary["maintainability_index"] > 50


def test_analyze_source_complex_branching_and_nesting() -> None:
    src = (
        "def process(a, b, c, d, e, f):\n"
        "    if a and b:\n"
        "        for i in c:\n"
        "            while d:\n"
        "                if e:\n"
        "                    if f:\n"
        "                        return i\n"
        "    elif b or c:\n"
        "        return 0\n"
        "    return -1\n"
    )
    res = mod.analyze_source(src, max_complexity=5, max_nesting=3)
    fn = res["functions"][0]
    assert fn["cyclomatic"] >= 8
    assert fn["max_nesting"] >= 4
    assert fn["params"] == 6
    assert fn["halstead"]["volume"] > 0
    assert any("extract_helper" in r for r in fn["recommendations"])
    assert any("guard_clause" in r for r in fn["recommendations"])
    assert any("parameter_object" in r for r in fn["recommendations"])


def test_detect_code_smells_unused_dead_and_unreachable() -> None:
    src = (
        "import json\n"
        "import math\n"
        "def demo(x):\n"
        "    if False:\n"
        "        return 1\n"
        "    try:\n"
        "        return math.sqrt(x)\n"
        "    except Exception:\n"
        "        pass\n"
        "    return 0\n"
        "    y = 2\n"
        "    return y\n"
    )
    out = mod.handle_tool("detect_code_smells", {"source": src})
    assert out["ok"] is True
    kinds = out["result"]["counts_by_kind"]
    assert kinds["unused_import"] == 1
    assert kinds["dead_branch"] == 1
    assert kinds["empty_except_handler"] == 1
    assert kinds["unreachable_code"] == 1


def test_check_cohesion_low_and_high() -> None:
    src = (
        "class Tight:\n"
        "    def __init__(self):\n"
        "        self.x = 1\n"
        "    def inc(self):\n"
        "        self.x += 1\n"
        "    def get(self):\n"
        "        return self.x\n"
        "class SplitMe:\n"
        "    def a(self):\n"
        "        return self.alpha\n"
        "    def b(self):\n"
        "        return self.beta\n"
        "    def c(self):\n"
        "        return self.gamma\n"
    )
    out = mod.handle_tool("check_cohesion", {"source": src})
    assert out["ok"] is True
    assert "SplitMe" in out["result"]["low_cohesion_classes"]
    assert "Tight" not in out["result"]["low_cohesion_classes"]


def test_analyze_files_and_rank_hotspots() -> None:
    files = {
        "a.py": "def tiny(x):\n    return x\n",
        "b.py": (
            "def branchy(x, y):\n"
            "    if x:\n"
            "        for i in y:\n"
            "            if i > 0:\n"
            "                return i\n"
            "    return 0\n"
        ),
    }
    multi = mod.handle_tool("analyze_files", {"files": files, "top_n": 1})
    assert multi["ok"] is True
    assert multi["result"]["file_count"] == 2
    assert multi["result"]["top_hotspots"][0]["qualname"] == "branchy"

    ranked = mod.handle_tool("rank_hotspots", {"files": files, "top_n": 2, "weights": {"complexity": 10}})
    assert ranked["ok"] is True
    assert ranked["result"]["hotspots"][0]["filename"] == "b.py"


def test_type_checking_and_all_exports_not_flagged_unused() -> None:
    src = (
        "from typing import TYPE_CHECKING\n"
        "import os\n"
        "if TYPE_CHECKING:\n"
        "    import collections\n"
        "__all__ = ['os']\n"
    )
    out = mod.detect_code_smells(src)
    unused_names = [s["name"] for s in out["smells"] if s["kind"] == "unused_import"]
    assert "os" not in unused_names
    assert "collections" not in unused_names


def test_error_handling_invalid_syntax_and_inputs() -> None:
    assert mod.handle_tool("analyze_source", {"source": "def broken(:"})["ok"] is False
    assert mod.handle_tool("analyze_files", {"files": {}})["ok"] is False
    assert mod.handle_tool("rank_hotspots", {"files": "bad"})["ok"] is False
    assert mod.handle_tool("nonexistent", {})["ok"] is False
    assert mod.handle_tool("analyze_source", "not-a-dict")["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "analyze_source", "--args", json.dumps({"source": "def ok():\n    return 1\n"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["summary"]["max_complexity"] == 1
