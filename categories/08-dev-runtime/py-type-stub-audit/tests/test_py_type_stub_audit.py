"""Tests for py-type-stub-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_type_stub_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-type-stub-audit"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_audit_annotations_fully_typed() -> None:
    src = (
        '"""Sample module."""\n'
        "COUNT: int = 1\n"
        "def add(a: int, b: int) -> int:\n"
        '    """Add two integers."""\n'
        "    return a + b\n"
    )
    out = mod.handle_tool("audit_annotations", {"source": src, "filename": "calc.py"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    cov = out["result"]["coverage"]
    assert cov["param_pct"] == 100.0
    assert cov["return_pct"] == 100.0
    assert cov["docstring_pct"] == 100.0
    assert out["result"]["untyped_public_count"] == 0


def test_audit_annotations_flags_untyped_public_and_ignores_private() -> None:
    src = (
        "def public_fn(x, y: int):\n"
        "    return x + y\n"
        "def _private(a):\n"
        "    return a\n"
    )
    out = mod.audit_annotations(src, include_private=False)
    assert out["untyped_public_count"] == 1
    assert out["untyped_public"][0]["missing_params"] == ["x"]
    assert out["untyped_public"][0]["missing_return"] is True
    assert out["coverage"]["return_total"] == 1


def test_find_any_leaks_and_legacy_generics() -> None:
    src = (
        "from typing import Any, List, Optional\n"
        "def transform(items: List[Any]) -> Optional[dict[str, Any]]:\n"
        "    return None\n"
    )
    out = mod.handle_tool("find_any_leaks", {"source": src})
    assert out["ok"] is True
    assert out["result"]["any_leak_count"] == 2
    assert out["result"]["legacy_generic_count"] == 2


def test_check_quality_gate_pass_and_fail() -> None:
    good = {"a.py": 'def f(x: int) -> int:\n    """Doc."""\n    return x\n'}
    bad = {"b.py": "from typing import Any\ndef g(x: Any, y):\n    return y\n"}
    passed = mod.handle_tool("check_quality_gate", {"files": good, "min_param_pct": 90, "max_any_count": 0})
    assert passed["ok"] is True
    assert passed["result"]["passed"] is True

    failed = mod.handle_tool("check_quality_gate", {"files": bad, "min_param_pct": 90, "min_return_pct": 90, "max_any_count": 0})
    assert failed["ok"] is True
    assert failed["result"]["passed"] is False
    assert len(failed["result"]["failures"]) >= 3


def test_generate_stub_public_class_and_func() -> None:
    src = (
        "MAX_SIZE: int = 100\n"
        "class Worker:\n"
        "    name: str\n"
        "    def __init__(self, name: str) -> None:\n"
        "        self.name = name\n"
        "    def run(self, task):\n"
        "        return task\n"
        "    def _secret_helper(self):\n"
        "        return 1\n"
        "def make(name: str) -> Worker:\n"
        "    return Worker(name)\n"
    )
    out = mod.handle_tool("generate_stub", {"source": src})
    assert out["ok"] is True
    stub = out["result"]["stub"]
    assert "MAX_SIZE: int" in stub
    assert "class Worker:" in stub
    assert "def run(self, task: Incomplete) -> Incomplete: ..." in stub
    assert "_secret_helper" not in stub
    assert "def make(name: str) -> Worker: ..." in stub


def test_audit_files_aggregates_and_ranks() -> None:
    files = {
        "typed.py": 'def ok(x: int) -> int:\n    """Ok."""\n    return x\n',
        "loose.py": "def bad(x, y):\n    return x\n",
    }
    out = mod.handle_tool("audit_files", {"files": files})
    assert out["ok"] is True
    assert out["result"]["file_count"] == 2
    assert out["result"]["files"][0]["filename"] == "loose.py"
    assert out["result"]["aggregate"]["overall_pct"] == 40.0


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("audit_annotations", {"source": "def broken(:"})["ok"] is False
    assert mod.handle_tool("audit_files", {"files": {}})["ok"] is False
    assert mod.handle_tool("check_quality_gate", {"files": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"source": "def ping(x: str) -> str:\n    \"\"\"Ping.\"\"\"\n    return x\n"})
    assert mod.main(["--tool", "audit_annotations", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["coverage"]["overall_pct"] == 100.0
