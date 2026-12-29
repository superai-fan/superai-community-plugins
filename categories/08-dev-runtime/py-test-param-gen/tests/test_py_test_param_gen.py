"""Tests for py-test-param-gen plugin."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_test_param_gen as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-test-param-gen"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest["intent_tags"]) == len({t.lower() for t in manifest["intent_tags"]})


def test_extract_signatures_typed_and_defaults() -> None:
    src = "def calc(n: int, label: str = 'x', *, flag: bool = False) -> int:\n    return n\ndef _priv():\n    return 0\n"
    out = mod.handle_tool("extract_signatures", {"source": src})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["function_count"] == 1
    assert len(out["result"]["functions"][0]["params"]) == 3


def test_build_edge_values_nullable_and_collections() -> None:
    opt_int = mod.handle_tool("build_edge_values", {"type_expr": "int | None"})["result"]
    assert opt_int["nullable"] is True
    assert None in opt_int["values"]
    assert 0 in opt_int["values"]

    lst = mod.handle_tool("build_edge_values", {"type_expr": "list[str]"})["result"]
    assert lst["resolved_base"] == "list"
    assert [] in lst["values"]


def test_generate_parametrize_linear_and_cartesian() -> None:
    src = "def combine(a: int, b: bool) -> int:\n    return a\n"
    lin = mod.handle_tool("generate_parametrize", {"source": src, "mode": "linear"})
    cart = mod.handle_tool("generate_parametrize", {"source": src, "mode": "cartesian", "max_cases": 20})
    assert lin["ok"] is True and cart["ok"] is True
    assert lin["result"]["functions"][0]["case_count"] == 5
    assert cart["result"]["functions"][0]["case_count"] == 8
    ast.parse(lin["result"]["functions"][0]["code"])


def test_generate_test_module_is_valid_python() -> None:
    src = "def ping() -> str:\n    return 'ok'\ndef add(a: int, b: int) -> int:\n    return a + b\n"
    out = mod.handle_tool("generate_test_module", {"source": src, "module_name": "my_math"})
    assert out["ok"] is True
    assert out["result"]["function_count"] == 2
    assert "import my_math as mod" in out["result"]["code"]
    ast.parse(out["result"]["code"])


def test_estimate_case_count() -> None:
    src = "def fn(a: int, b: str, c: bool):\n    return a\n"
    out = mod.handle_tool("estimate_case_count", {"source": src})
    assert out["ok"] is True
    assert out["result"]["total_linear"] < out["result"]["total_cartesian"]


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("generate_parametrize", {"source": "def (:"})["ok"] is False
    assert mod.handle_tool("generate_parametrize", {"source": "def f(): pass", "mode": "bogus"})["ok"] is False
    assert mod.handle_tool("generate_parametrize", {"source": "def f(): pass", "max_cases": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    src = "def double(n: int) -> int:\n    return n * 2\n"
    assert mod.main(["--tool", "estimate_case_count", "--args", json.dumps({"source": src})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["total_linear"] == 4
