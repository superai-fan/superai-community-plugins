"""Tests for superai-py-typing-strict."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-py-typing-strict"
    assert data["slug"] == "py-typing-strict"
    assert data["category"] == "开发与运行时"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.lower() for t in tags})
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(data["summary_en"]) <= 280
    assert 8 <= len(data["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_audit_strict_readiness_detects_all_rules() -> None:
    source = (
        "from typing import Any, List, Optional\n"
        "def messy(raw, items: list, opt: Optional[int], limit: int = None) -> List[Any]:\n"
        "    return items  # type: ignore\n"
    )
    res = handle_tool("audit_strict_readiness", {"source": source})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"TS001", "TS002", "TS003", "TS004", "TS005", "TS006"}.issubset(rules)
    assert res["result"]["strict_ready"] is False


def test_audit_strict_readiness_clean_passes() -> None:
    source = (
        "def compute(values: list[int], limit: int | None = None) -> int:\n"
        "    return sum(values[:limit])\n"
    )
    res = handle_tool("audit_strict_readiness", {"source": source})
    assert res["ok"] is True
    assert res["result"]["strict_ready"] is True
    assert res["result"]["score"] == 100


def test_audit_type_ignores() -> None:
    source = "x = 1  # type: ignore\ny = 2  # type: ignore[arg-type]\n"
    res = handle_tool("audit_type_ignores", {"source": source})
    assert res["ok"] is True
    assert res["result"]["total"] == 2
    assert res["result"]["unscoped_count"] == 1


def test_score_annotation_coverage() -> None:
    source = (
        "def half(a: int, b):\n    return a\n"
        "def full(x: int) -> int:\n    return x\n"
    )
    res = handle_tool("score_annotation_coverage", {"source": source})
    assert res["ok"] is True
    assert res["result"]["function_count"] == 2
    assert res["result"]["return_coverage"] == 0.5
    assert res["result"]["param_coverage"] == 0.67


def test_audit_readiness_batch_and_waves() -> None:
    files = [
        {"path": "ready.py", "source": "def ok(x: int) -> int:\n    return x\n"},
        {"path": "mid.py", "source": "from typing import Any\ndef m(x: Any, y: Any) -> Any:\n    return x\n"},
        {"path": "old.py", "source": "def a(x, y, z):\n    return x\ndef b(p, q):\n    return p\n"},
    ]
    res = handle_tool("plan_strict_waves", {"files": files})
    assert res["ok"] is True
    waves = res["result"]["waves"]
    assert "ready.py" in waves["wave_1_ready"]
    assert "mid.py" in waves["wave_2_quick_fixes"]
    assert "old.py" in waves["wave_3_refactor"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_strict_readiness", {"source": "def bad(:"})["ok"] is False
    assert handle_tool("audit_readiness_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "def ok(n: int) -> int:\n    return n\n"})
    assert main(["--tool", "audit_strict_readiness", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["strict_ready"] is True
    assert main(["--tool", "audit_strict_readiness", "--args", "{bad"]) == 1
