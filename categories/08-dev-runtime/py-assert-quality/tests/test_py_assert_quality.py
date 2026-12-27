"""Tests for superai-py-assert-quality."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-assert-quality"
    assert data["slug"] == "py-assert-quality"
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


def test_audit_assertions_detects_all_rules() -> None:
    const_kw = "assert " + "True"
    source = (
        "import pytest\n"
        "def test_weak(val, items):\n"
        f"    {const_kw}\n"
        "    assert val == val\n"
        "    assert val == 0.3\n"
        "    assert len(items) >= 0\n"
        "    assert not (val == 1)\n"
        "    with pytest.raises(ValueError):\n"
        "        int('x')\n"
        "def test_empty():\n"
        "    x = 1 + 1\n"
    )
    res = handle_tool("audit_assertions", {"source": source})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"AQ001", "AQ002", "AQ003", "AQ004", "AQ005", "AQ006", "AQ007"}.issubset(rules)


def test_audit_assertions_clean_test_scores_100() -> None:
    source = (
        "import pytest\n"
        "def test_good():\n"
        "    total = 2 + 2\n"
        "    assert total == 4\n"
        "    with pytest.raises(ValueError, match='invalid'):\n"
        "        raise ValueError('invalid input')\n"
    )
    res = handle_tool("audit_assertions", {"source": source})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_audit_assertions_batch_ranking() -> None:
    files = [
        {"path": "test_ok.py", "source": "def test_a():\n    assert 1 + 1 == 2\n"},
        {"path": "test_bad.py", "source": "def test_b():\n    x = 1\n"},
    ]
    res = handle_tool("audit_assertions_batch", {"files": files})
    assert res["ok"] is True
    assert res["result"]["ranked_files"][0]["path"] == "test_bad.py"


def test_score_test_density() -> None:
    source = (
        "def test_strong():\n    assert 2 * 3 == 6\n"
        "def test_zero():\n    x = 1\n"
    )
    res = handle_tool("score_test_density", {"source": source})
    assert res["ok"] is True
    assert res["result"]["strong_tests"] == 1
    assert res["result"]["weak_tests"] == 1


def test_find_zero_assert_tests() -> None:
    source = "def test_no_check():\n    value = 42\ndef test_ok():\n    assert 2 + 2 == 4\n"
    res = handle_tool("find_zero_assert_tests", {"source": source})
    assert res["ok"] is True
    assert res["result"]["tests"] == ["test_no_check"]


def test_suggest_assert_fixes() -> None:
    source = "def test_float(score):\n    assert score == 0.5\n"
    res = handle_tool("suggest_assert_fixes", {"source": source})
    assert res["ok"] is True
    assert res["result"]["fix_count"] == 1
    assert "pytest.approx" in res["result"]["fixes"][0]["suggested_fix"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_assertions", {"source": "def broken(:"})["ok"] is False
    assert handle_tool("audit_assertions_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "def test_ok():\n    assert len('ab') == 2\n"})
    assert main(["--tool", "audit_assertions", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "audit_assertions", "--args", "{bad"]) == 1
