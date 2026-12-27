"""Tests for py-async-lint-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_async_lint_kit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-async-lint-kit"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_audit_async_detects_all_rules() -> None:
    src = (
        "import asyncio\nimport time\n"
        "async def helper():\n    return 1\n"
        "async def main_job(items):\n"
        "    loop = asyncio.get_event_loop()\n"
        "    time.sleep(1)\n"
        "    helper()\n"
        "    asyncio.create_task(helper())\n"
        "    await asyncio.gather(helper())\n"
        "    for item in items:\n"
        "        await asyncio.sleep(0.1)\n"
        "    return loop\n"
    )
    out = mod.handle_tool("audit_async", {"source": src})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"AS001", "AS002", "AS003", "AS004", "AS005", "AS006"}.issubset(codes)


def test_clean_async_gets_grade_a() -> None:
    src = (
        "import asyncio\n"
        "async def fetch():\n"
        "    await asyncio.sleep(0.01)\n"
        "    return 'ok'\n"
        "async def run():\n"
        "    async with asyncio.timeout(5):\n"
        "        return await asyncio.gather(fetch())\n"
    )
    out = mod.handle_tool("audit_async", {"source": src})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_find_blocking_and_unawaited() -> None:
    src = (
        "import time\n"
        "async def worker():\n    return 1\n"
        "async def driver():\n    time.sleep(2)\n    worker()\n"
    )
    assert mod.handle_tool("find_blocking_calls", {"source": src})["result"]["count"] == 1
    assert mod.handle_tool("find_unawaited_calls", {"source": src})["result"]["count"] == 1


def test_audit_files_cross_file_async_detection() -> None:
    files = {
        "a.py": "async def remote_op():\n    return 1\n",
        "b.py": "async def caller():\n    remote_op()\n",
    }
    out = mod.handle_tool("audit_files", {"files": files})
    assert out["ok"] is True
    assert out["result"]["counts_by_code"]["AS002"] == 1


def test_explain_rule_and_errors() -> None:
    assert mod.handle_tool("explain_rule", {})["result"]["count"] == 6
    assert mod.handle_tool("explain_rule", {"code": "as001"})["ok"] is True
    assert mod.handle_tool("explain_rule", {"code": "AS999"})["ok"] is False
    assert mod.handle_tool("audit_async", {"source": "async def (:"})["ok"] is False
    assert mod.handle_tool("audit_files", {"files": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    src = "import time\nasync def f():\n    time.sleep(1)\n"
    assert mod.main(["--tool", "find_blocking_calls", "--args", json.dumps({"source": src})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["count"] == 1


def test_path_blocking_method_detected() -> None:
    src = "async def read_cfg(p):\n    return p.read_text()\n"
    out = mod.handle_tool("find_blocking_calls", {"source": src})
    assert out["ok"] is True
    assert out["result"]["count"] == 1
