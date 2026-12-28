"""Tests for superai-py-doc-doctest-qa."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-doc-doctest-qa"
    assert data["slug"] == "py-doc-doctest-qa"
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


def test_audit_doctests_clean_passes() -> None:
    source = (
        "def add_one(num):\n"
        '    """Add one to num.\n\n'
        "    >>> val = add_one(2)\n"
        "    >>> val\n"
        "    3\n"
        '    """\n'
        "    return num + 1\n"
    )
    res = handle_tool("audit_doctests", {"source": source, "require_output": True})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    assert res["result"]["block_count"] == 2
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_audit_doctests_detects_all_rules() -> None:
    source = (
        "def broken():\n"
        '    """Show issues.\n\n'
        "    >>>\n"
        "    >>> missing_sym(1) \n"
        "    >>> def bad(:\n"
        "    >>> if True:\n"
        "        return 1\n"
        "    >>> 1 + 2\n"
        '    """\n'
        "    return 0\n"
    )
    res = handle_tool("audit_doctests", {"source": source, "require_output": True})
    assert res["ok"] is True
    rules = set(res["result"]["by_rule"].keys())
    assert {"DT001", "DT002", "DT003", "DT004", "DT005"}.issubset(rules)


def test_extract_doctest_blocks_multiline_continuation() -> None:
    source = (
        "def sample():\n"
        '    """Multiline snippet.\n\n'
        "    >>> for i in range(2):\n"
        "...     print(i)\n"
        "    0\n"
        "    1\n"
        '    """\n'
        "    pass\n"
    )
    res = handle_tool("extract_doctest_blocks", {"source": source})
    assert res["ok"] is True
    assert res["result"]["block_count"] == 1
    blk = res["result"]["blocks"][0]
    assert "for i in range(2):\n    print(i)" in blk["code"]
    assert blk["expected"] == "0\n1"


def test_check_doctest_syntax() -> None:
    source = (
        "def f():\n"
        '    """Mixed.\n'
        "    >>> 1 + 1\n"
        "    2\n"
        "    >>> (1 +\n"
        '    """\n'
        "    pass\n"
    )
    res = handle_tool("check_doctest_syntax", {"source": source})
    assert res["ok"] is True
    assert res["result"]["total_blocks"] == 2
    assert res["result"]["valid_blocks"] == 1
    assert res["result"]["error_count"] == 1


def test_score_doctest_coverage() -> None:
    source = (
        "def documented():\n"
        '    """Has example.\n    >>> documented()\n    1\n    """\n'
        "    return 1\n"
        "def undocumented():\n"
        '    """No example."""\n'
        "    return 2\n"
        "def _private():\n"
        "    return 3\n"
    )
    res = handle_tool("score_doctest_coverage", {"source": source})
    assert res["ok"] is True
    assert res["result"]["public_count"] == 2
    assert res["result"]["covered_count"] == 1
    assert res["result"]["coverage_ratio"] == 0.5
    assert res["result"]["uncovered"] == ["undocumented"]


def test_audit_doctests_batch() -> None:
    files = [
        {"path": "good.py", "source": 'def g():\n    """Ok.\n    >>> g()\n    1\n    """\n    return 1\n'},
        {"path": "bad.py", "source": 'def h():\n    """Bad.\n    >>> undef_fn()\n    """\n    return 2\n'},
    ]
    res = handle_tool("audit_doctests_batch", {"files": files})
    assert res["ok"] is True
    assert res["result"]["ranked_files"][0]["path"] == "bad.py"
    assert res["result"]["ranked_files"][0]["score"] < res["result"]["ranked_files"][1]["score"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_doctests", {"source": "def broken(:"})["ok"] is False
    assert handle_tool("audit_doctests_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": 'def ok():\n    """Doc.\n    >>> ok()\n    True\n    """\n    return True\n'})
    assert main(["--tool", "audit_doctests", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "audit_doctests", "--args", "{bad"]) == 1
