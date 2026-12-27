"""Tests for dead-code-py-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dead_code_py_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dead-code-py-audit"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_audit_dead_code_comprehensive() -> None:
    src = (
        "_UNUSED_CONST = 99\n"
        "def _orphan():\n"
        "    return 1\n"
        "class _DeadClass:\n"
        "    pass\n"
        "def public(x, unused_arg):\n"
        "    tmp = x + 1\n"
        "    list = [1, 2]\n"
        "    return len(list)\n"
        "    dead = 3\n"
    )
    out = mod.handle_tool("audit_dead_code", {"source": src, "filename": "sample.py"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    kinds = out["result"]["counts_by_kind"]
    assert kinds["unused_private_variable"] == 1
    assert kinds["unused_private_function"] == 1
    assert kinds["unused_private_class"] == 1
    assert kinds["unused_argument"] == 1
    assert kinds["unused_local"] == 2
    assert kinds["shadowed_builtin"] == 1
    assert kinds["unreachable_code"] == 1
    assert kinds["empty_stub"] == 1


def test_audit_files_respects_cross_file_reference() -> None:
    files = {
        "a.py": "def _shared():\n    return 42\n",
        "b.py": "from a import _shared\ndef run():\n    return _shared()\n",
    }
    out = mod.handle_tool("audit_files", {"files": files})
    assert out["ok"] is True
    assert out["result"]["finding_count"] == 0


def test_find_unreachable_statements() -> None:
    src = "def f(a):\n    if a:\n        raise ValueError('bad')\n        x = 1\n    return 0\n"
    out = mod.handle_tool("find_unreachable", {"source": src})
    assert out["ok"] is True
    assert out["result"]["count"] == 1
    assert "raise" in out["result"]["findings"][0]["message"]


def test_find_shadowed_builtins() -> None:
    src = "def fetch(id: int, type: str):\n    return f'{type}:{id}'\n"
    out = mod.handle_tool("find_shadowed_builtins", {"source": src})
    assert out["ok"] is True
    names = {f["name"] for f in out["result"]["findings"]}
    assert names == {"id", "type"}


def test_find_empty_stubs_ignores_exceptions_and_abstract() -> None:
    src = (
        "class MyCustomError(Exception):\n    pass\n"
        "class EmptyBox:\n    pass\n"
        "@abstractmethod\ndef contract(self):\n    ...\n"
        "def todo():\n    '''Placeholder.'''\n    ...\n"
    )
    out = mod.handle_tool("find_empty_stubs", {"source": src})
    assert out["ok"] is True
    names = {f["name"] for f in out["result"]["findings"]}
    assert names == {"EmptyBox", "todo"}


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("audit_dead_code", {"source": "def (:"})["ok"] is False
    assert mod.handle_tool("audit_files", {"files": {}})["ok"] is False
    assert mod.handle_tool("find_unreachable", {"source": 123})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"source": "def f():\n    return 1\n    x = 2\n"})
    assert mod.main(["--tool", "find_unreachable", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["count"] == 1
