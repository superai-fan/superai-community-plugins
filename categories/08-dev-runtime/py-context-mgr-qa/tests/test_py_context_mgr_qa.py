"""Tests for py-context-mgr-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_context_mgr_qa as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-context-mgr-qa"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest["intent_tags"]) == len({t.lower() for t in manifest["intent_tags"]})


def test_audit_resources_flags_all_rules() -> None:
    body = "\n".join(f"        v{i} = {i}" for i in range(12))
    src = (
        "stream = open('data.txt')\n"
        "lock.acquire()\n"
        "class HalfCtx:\n"
        "    def __enter__(self):\n        return self\n"
        "class SwallowCtx:\n"
        "    def __enter__(self):\n        return self\n"
        "    def __exit__(self, *args):\n        return True\n"
        "with open('x.txt') as f1:\n"
        "    with open('y.txt') as f2:\n"
        f"{body}\n"
    )
    out = mod.handle_tool("audit_resources", {"source": src, "max_with_statements": 10})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"CM001", "CM002", "CM003", "CM004", "CM005", "CM006"}.issubset(codes)


def test_clean_context_usage_gets_grade_a() -> None:
    src = (
        "class SafeCtx:\n"
        "    def __enter__(self):\n        return self\n"
        "    def __exit__(self, exc_type, exc, tb):\n        return False\n"
        "with SafeCtx() as ctx, open('a.txt') as stream:\n"
        "    data = stream.read()\n"
    )
    out = mod.handle_tool("audit_resources", {"source": src})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_find_unmanaged_and_protocol_filters() -> None:
    src = (
        "tmp = NamedTemporaryFile()\n"
        "class AsyncHalf:\n"
        "    async def __aenter__(self):\n        return self\n"
    )
    assert mod.handle_tool("find_unmanaged_resources", {"source": src})["result"]["count"] == 1
    assert mod.handle_tool("check_protocol_pairs", {"source": src})["result"]["count"] == 1


def test_audit_files_aggregates() -> None:
    files = {"a.py": "open('x')\n", "b.py": "with open('x') as stream:\n    pass\n"}
    out = mod.handle_tool("audit_files", {"files": files})
    assert out["ok"] is True
    assert out["result"]["file_count"] == 2
    assert out["result"]["counts_by_code"]["CM001"] == 1


def test_explain_rule_and_errors() -> None:
    assert mod.handle_tool("explain_rule", {})["result"]["count"] == 6
    assert mod.handle_tool("explain_rule", {"code": "cm001"})["ok"] is True
    assert mod.handle_tool("explain_rule", {"code": "CM999"})["ok"] is False
    assert mod.handle_tool("audit_resources", {"source": "with (:"})["ok"] is False
    assert mod.handle_tool("audit_files", {"files": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    src = "with open('x') as f:\n    f.read()\n"
    assert mod.main(["--tool", "audit_resources", "--args", json.dumps({"source": src})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"


def test_lock_in_try_finally_is_allowed() -> None:
    src = "try:\n    lock.acquire()\nfinally:\n    lock.release()\n"
    assert mod.handle_tool("find_unmanaged_resources", {"source": src})["result"]["count"] == 0
