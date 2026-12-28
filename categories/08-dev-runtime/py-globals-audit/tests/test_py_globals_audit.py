"""Tests for py-globals-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_globals_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-globals-audit"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_audit_detects_all_rules() -> None:
    src = (
        "import datetime\n"
        "CACHE = {}\n"
        "print('loaded')\n"
        "def add(item, bucket=[], ts=datetime.datetime.now()):\n"
        "    global CACHE\n"
        "    count = 0\n"
        "    def inner():\n"
        "        nonlocal count\n"
        "        count += 1\n"
        "    inner()\n"
        "    return bucket\n"
    )
    out = mod.handle_tool("audit_module_state", {"source": src})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"GL001", "GL002", "GL003", "GL004", "GL005", "GL006"}.issubset(codes)


def test_clean_immutable_module_gets_grade_a() -> None:
    src = (
        "import re\n"
        "TAGS = ('a', 'b')\n"
        "PAT = re.compile(r'^[a-z]+$')\n"
        "def process(items=None):\n"
        "    return list(items or TAGS)\n"
        "if __name__ == '__main__':\n"
        "    print(process())\n"
    )
    out = mod.handle_tool("audit_module_state", {"source": src})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_find_mutable_defaults_and_side_effects() -> None:
    src = "def f(a=[], b={}):\n    return a, b\nsetup_app()\n"
    assert mod.handle_tool("find_mutable_defaults", {"source": src})["result"]["count"] == 2
    assert mod.handle_tool("find_import_side_effects", {"source": src})["result"]["count"] == 1


def test_audit_files_aggregates() -> None:
    files = {"a.py": "DATA = []\n", "b.py": "CONST = (1, 2)\n"}
    out = mod.handle_tool("audit_files", {"files": files})
    assert out["ok"] is True
    assert out["result"]["file_count"] == 2
    assert out["result"]["total_findings"] == 1


def test_explain_rule_and_errors() -> None:
    assert mod.handle_tool("explain_rule", {})["result"]["count"] == 6
    assert mod.handle_tool("explain_rule", {"code": "gl001"})["ok"] is True
    assert mod.handle_tool("explain_rule", {"code": "GL999"})["ok"] is False
    assert mod.handle_tool("audit_module_state", {"source": "def (:"})["ok"] is False
    assert mod.handle_tool("audit_files", {"files": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    src = "def f(x=[]):\n    return x\n"
    assert mod.main(["--tool", "find_mutable_defaults", "--args", json.dumps({"source": src})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["count"] == 1


def test_annotated_mutable_global_flagged() -> None:
    src = "REGISTRY: dict[str, int] = {}\n"
    out = mod.handle_tool("audit_module_state", {"source": src})
    assert out["ok"] is True
    assert out["result"]["counts_by_code"]["GL002"] == 1
