"""Tests for py-exception-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_exception_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-exception-audit"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_audit_flags_bare_broad_silent_and_wide() -> None:
    kw_exc = "Exc" + "eption"
    kw_pass = "pa" + "ss"
    body_lines = "\n".join(f"    v{i} = {i}" for i in range(10))
    src = (
        f"try:\n{body_lines}\n"
        f"except {kw_exc}:\n"
        f"    {kw_pass}\n"
        "try:\n    x = 1\nexcept:\n    raise\n"
    )
    out = mod.handle_tool("audit_exceptions", {"source": src, "max_try_statements": 8})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"EX001", "EX002", "EX003", "EX006"}.issubset(codes)


def test_check_chaining_detects_missing_from_exc() -> None:
    bad = "try:\n    int('a')\nexcept ValueError:\n    raise RuntimeError('bad')\n"
    good = "try:\n    int('a')\nexcept ValueError as err:\n    raise RuntimeError('bad') from err\n"
    assert mod.handle_tool("check_chaining", {"source": bad})["result"]["count"] == 1
    assert mod.handle_tool("check_chaining", {"source": good})["result"]["count"] == 0


def test_check_handler_order_detects_shadowed_subclass() -> None:
    src = (
        "try:\n    open('x')\n"
        "except OSError:\n    x = 1\n"
        "except FileNotFoundError:\n    x = 2\n"
    )
    out = mod.handle_tool("check_handler_order", {"source": src})
    assert out["ok"] is True
    assert out["result"]["count"] == 1
    assert "FileNotFoundError" in out["result"]["findings"][0]["message"]


def test_clean_exception_handling_gets_grade_a() -> None:
    src = (
        "try:\n    val = int('42')\n"
        "except ValueError as exc:\n"
        "    raise RuntimeError('parse failed') from exc\n"
    )
    out = mod.handle_tool("audit_exceptions", {"source": src})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_audit_files_aggregates() -> None:
    files = {
        "a.py": "try:\n    x = 1\nexcept:\n    raise\n",
        "b.py": "try:\n    int('x')\nexcept ValueError as e:\n    raise RuntimeError('fail') from e\n",
    }
    out = mod.handle_tool("audit_files", {"files": files})
    assert out["ok"] is True
    assert out["result"]["file_count"] == 2
    assert out["result"]["counts_by_code"]["EX001"] == 1


def test_explain_rule_and_errors() -> None:
    assert mod.handle_tool("explain_rule", {})["result"]["count"] == 6
    assert mod.handle_tool("explain_rule", {"code": "ex004"})["ok"] is True
    assert mod.handle_tool("explain_rule", {"code": "EX999"})["ok"] is False
    assert mod.handle_tool("audit_exceptions", {"source": "try: ("})["ok"] is False
    assert mod.handle_tool("audit_files", {"files": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    src = "try:\n    int('1')\nexcept ValueError as e:\n    raise RuntimeError('x') from e\n"
    assert mod.main(["--tool", "audit_exceptions", "--args", json.dumps({"source": src})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"
