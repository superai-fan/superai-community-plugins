"""Tests for py-magic-num-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_magic_num_lint as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-magic-num-lint"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_audit_literals_detects_all_rules() -> None:
    long_str = "x" * 130
    src = (
        "def compute(a, b, c):\n"
        "    rate = 0.0825\n"
        "    x = 'active_user'\n"
        "    y = 'active_user'\n"
        "    z = 'active_user'\n"
        "    k = 1 if a else (2 if b else c)\n"
        "    p, q, r, s, t = (1, 2, 1, 2, 1)\n"
        f"    note = '{long_str}'\n"
        "    return rate, x, y, z, k, p, q, r, s, t, note\n"
    )
    out = mod.handle_tool("audit_literals", {"source": src})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"MN001", "MN002", "MN003", "MN004", "MN005"}.issubset(codes)


def test_clean_named_constants_get_grade_a() -> None:
    src = (
        "TAX_RATE = 0.0825\n"
        "STATUS_ACTIVE = 'active'\n"
        "def price(amount: float) -> float:\n"
        '    """Compute total price."""\n'
        "    return amount * (1 + TAX_RATE)\n"
    )
    out = mod.handle_tool("audit_literals", {"source": src})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_find_magic_numbers_and_duplicate_strings() -> None:
    src = (
        "def fn():\n"
        "    ttl = 3600\n"
        "    a = 'pending'\n    b = 'pending'\n    c = 'pending'\n"
        "    return ttl, a, b, c\n"
    )
    assert mod.handle_tool("find_magic_numbers", {"source": src})["result"]["count"] == 1
    assert mod.handle_tool("find_duplicate_strings", {"source": src})["result"]["count"] == 1


def test_suggest_constants_emits_declarations() -> None:
    src = (
        "def fn():\n"
        "    return 3600, 'retry_later', 'retry_later', 'retry_later'\n"
    )
    out = mod.handle_tool("suggest_constants", {"source": src})
    assert out["ok"] is True
    assert out["result"]["count"] == 2
    assert "NUM_3600 = 3600" in out["result"]["block"]
    assert "STR_RETRY_LATER = 'retry_later'" in out["result"]["block"]


def test_audit_files_aggregates() -> None:
    files = {"a.py": "TIMEOUT = 30\n", "b.py": "def f():\n    return 86400\n"}
    out = mod.handle_tool("audit_files", {"files": files})
    assert out["ok"] is True
    assert out["result"]["file_count"] == 2
    assert out["result"]["counts_by_code"]["MN001"] == 1


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("audit_literals", {"source": "def (:"})["ok"] is False
    assert mod.handle_tool("audit_files", {"files": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    src = "def f(x):\n    return x * 42\n"
    assert mod.main(["--tool", "find_magic_numbers", "--args", json.dumps({"source": src})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["count"] == 1
