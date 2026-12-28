"""Tests for py-pytest-gap-scan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_pytest_gap_scan as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-pytest-gap-scan"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_audit_test_file_flags_trivial_empty_skip_and_mocks() -> None:
    src = (
        "import pytest\n"
        "def test_empty():\n"
        "    x = 1 + 1\n"
        "    _ = x\n"
        "def test_trivial():\n"
        "    assert True\n"
        "@pytest.mark.skip(reason='later')\n"
        "def test_skipped():\n"
        "    assert 1 == 2\n"
        "def test_overmocked(monkeypatch):\n"
        "    a = Mock(); b = Mock(); c = MagicMock(); d = patch('x')\n"
        "    assert a is not None\n"
    )
    out = mod.handle_tool("audit_test_file", {"source": src, "max_mocks_per_test": 3})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"TST001", "TST002", "TST003", "TST004"}.issubset(codes)


def test_find_api_gaps_matches_calls_and_names() -> None:
    sources = {
        "svc.py": (
            "def compute(a, b):\n    return a + b\n"
            "def export_report(x):\n    if x:\n        return str(x)\n    return ''\n"
            "def _helper():\n    return 0\n"
        )
    }
    tests = {
        "test_svc.py": "def test_compute_basic():\n    assert compute(1, 2) == 3\n"
    }
    out = mod.handle_tool("find_api_gaps", {"sources": sources, "tests": tests})
    assert out["ok"] is True
    res = out["result"]
    assert res["total_public_apis"] == 2
    assert res["covered_count"] == 1
    assert res["untested_apis"][0]["name"] == "export_report"


def test_recommend_test_cases_ranks_by_complexity() -> None:
    sources = {
        "calc.py": (
            "def tiny(x):\n    return x\n"
            "def complex_flow(a, b, c):\n"
            "    if a:\n"
            "        for i in b:\n"
            "            if i > c:\n"
            "                return i\n"
            "    return 0\n"
        )
    }
    out = mod.handle_tool("recommend_test_cases", {"sources": sources, "tests": {}, "top_n": 2})
    assert out["ok"] is True
    recs = out["result"]["recommendations"]
    assert recs[0]["qualname"] == "complex_flow"
    assert recs[0]["priority"] == "high"
    assert recs[0]["suggested_test_name"] == "test_complex_flow"


def test_score_suite_health_good_vs_weak() -> None:
    src = {"m.py": "def add(a, b):\n    return a + b\n"}
    good_t = {"test_m.py": "def test_add():\n    assert add(2, 3) == 5\n"}
    weak_t = {"test_m.py": "def test_nothing():\n    x = 1\n"}
    good_score = mod.score_suite_health(src, good_t)["score"]
    weak_score = mod.score_suite_health(src, weak_t)["score"]
    assert good_score == 100.0
    assert weak_score < 50.0


def test_list_test_inventory_classes_and_fixtures() -> None:
    src = (
        "class TestSuite:\n"
        "    def test_case(self, tmp_path):\n"
        "        assert tmp_path is not None\n"
    )
    out = mod.handle_tool("list_test_inventory", {"source": src})
    assert out["ok"] is True
    t = out["result"]["tests"][0]
    assert t["name"] == "TestSuite::test_case"
    assert t["fixtures"] == ["tmp_path"]
    assert t["assertions"] == 1


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("audit_test_file", {"source": "def (:"})["ok"] is False
    assert mod.handle_tool("find_api_gaps", {"sources": {}, "tests": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"source": "def test_sum():\n    assert 1 + 2 == 3\n"})
    assert mod.main(["--tool", "audit_test_file", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["finding_count"] == 0
