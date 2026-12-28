"""Tests for py-perf-hotspot plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_perf_hotspot as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-perf-hotspot"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest["intent_tags"]) == len({t.lower() for t in manifest["intent_tags"]})


def test_audit_performance_detects_all_rules() -> None:
    src = (
        "import re\n"
        "def slow(items, other):\n"
        "    out = ''\n"
        "    pat = re.compile(r'^[a-z]+$')\n"
        "    for x in items:\n"
        "        out += x\n"
        "        if x in ['a', 'b', 'c']:\n"
        "            for y in other:\n"
        "                pass\n"
        "    first = sorted(items)[0]\n"
        "    total = sum([len(z) for z in items])\n"
        "    return out, pat, first, total\n"
    )
    out = mod.handle_tool("audit_performance", {"source": src})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"PF001", "PF002", "PF003", "PF004", "PF005", "PF006"}.issubset(codes)


def test_clean_fast_code_gets_grade_a() -> None:
    src = (
        "import re\n"
        "ALLOWED = frozenset({'a', 'b', 'c'})\n"
        "PAT = re.compile(r'^[a-z]+$')\n"
        "def fast(items):\n"
        "    parts = [x for x in items if x in ALLOWED]\n"
        "    return ''.join(parts), min(items), sum(len(z) for z in items)\n"
    )
    out = mod.handle_tool("audit_performance", {"source": src})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_find_nested_and_loop_alloc_filters() -> None:
    src = (
        "def fn(xs, ys):\n"
        "    buf = ''\n"
        "    for x in xs:\n"
        "        buf += x\n"
        "        for y in ys:\n"
        "            pass\n"
        "    return buf\n"
    )
    assert mod.handle_tool("find_nested_loops", {"source": src})["result"]["count"] == 1
    assert mod.handle_tool("find_loop_allocs", {"source": src})["result"]["count"] == 1


def test_audit_files_aggregates() -> None:
    files = {"a.py": "def f(xs):\n    return sorted(xs)[0]\n", "b.py": "def g(xs):\n    return min(xs)\n"}
    out = mod.handle_tool("audit_files", {"files": files})
    assert out["ok"] is True
    assert out["result"]["file_count"] == 2
    assert out["result"]["counts_by_code"]["PF005"] == 1


def test_explain_rule_and_errors() -> None:
    assert mod.handle_tool("explain_rule", {})["result"]["count"] == 6
    assert mod.handle_tool("explain_rule", {"code": "pf004"})["ok"] is True
    assert mod.handle_tool("explain_rule", {"code": "PF999"})["ok"] is False
    assert mod.handle_tool("audit_performance", {"source": "for (:"})["ok"] is False
    assert mod.handle_tool("audit_files", {"files": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    src = "def f(xs):\n    return min(xs)\n"
    assert mod.main(["--tool", "audit_performance", "--args", json.dumps({"source": src})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"


def test_sorted_minus_one_suggests_max() -> None:
    src = "def top(xs):\n    return sorted(xs)[-1]\n"
    out = mod.handle_tool("audit_performance", {"source": src})
    assert "max()" in out["result"]["findings"][0]["message"]
