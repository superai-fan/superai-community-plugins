"""Tests for superai-py-error-msg-lint."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-error-msg-lint"
    assert data["slug"] == "py-error-msg-lint"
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


def test_lint_error_messages_detects_all_rules() -> None:
    sens_var = "user_" + "pass" + "word"
    broad_exc = "Exc" + "eption"
    source = (
        f"def check_user(user_id, {sens_var}):\n"
        "    assert user_id\n"
        "    if not user_id:\n"
        "        raise ValueError()\n"
        "    if user_id == 1:\n"
        "        raise ValueError('failed')\n"
        "    if user_id == 2:\n"
        "        raise ValueError('bad id')\n"
        "    if user_id == 3:\n"
        f"        raise {broad_exc}(f'rejected value={{{sens_var}}}')\n"
        "    if user_id == 4:\n"
        "        raise RuntimeError('Static message without context id')\n"
    )
    res = handle_tool("lint_error_messages", {"source": source, "min_length": 12})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"EM001", "EM002", "EM003", "EM004", "EM005", "EM006", "EM007"}.issubset(rules)


def test_lint_error_messages_clean_passes() -> None:
    source = (
        "def load_order(order_id):\n"
        "    if order_id <= 0:\n"
        "        raise ValueError(f'Order id {order_id} must be positive')\n"
        "    assert order_id > 0, 'order_id invariant violated'\n"
    )
    res = handle_tool("lint_error_messages", {"source": source})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_lint_error_batch_ranking() -> None:
    files = [
        {"path": "good.py", "source": "def f(x):\n    raise ValueError(f'Bad value {x} expected > 0')\n"},
        {"path": "bad.py", "source": "def g(x):\n    raise ValueError()\n"},
    ]
    res = handle_tool("lint_error_batch", {"files": files})
    assert res["ok"] is True
    ranked = res["result"]["ranked_files"]
    assert ranked[0]["path"] == "bad.py"
    assert ranked[0]["score"] < ranked[1]["score"]


def test_extract_error_catalog() -> None:
    source = (
        "def parse(raw):\n"
        "    if not raw:\n"
        "        raise ValueError('Payload {} is empty'.format(raw))\n"
        "    assert len(raw) > 0, 'empty raw payload'\n"
    )
    res = handle_tool("extract_error_catalog", {"source": source})
    assert res["ok"] is True
    assert res["result"]["total"] == 2
    assert res["result"]["entries"][0]["message_kind"] == "format"
    assert "raw" in res["result"]["entries"][0]["interpolated_vars"]


def test_score_diagnostic_clarity() -> None:
    source = (
        "def f(a):\n"
        "    raise ValueError('error')\n"
        "def g(b):\n"
        "    raise ValueError(f'Missing required record id={b}')\n"
    )
    res = handle_tool("score_diagnostic_clarity", {"source": source})
    assert res["ok"] is True
    assert res["result"]["statement_count"] == 2
    assert res["result"]["context_ratio"] == 0.5
    assert res["result"]["generic_ratio"] == 0.5


def test_suggest_error_rewrites() -> None:
    source = "def f(x):\n    raise ValueError('invalid')\n"
    res = handle_tool("suggest_error_rewrites", {"source": source})
    assert res["ok"] is True
    assert res["result"]["rewrite_count"] == 1
    assert "Invalid state" in res["result"]["rewrites"][0]["suggested_rewrite"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("lint_error_messages", {"source": "def broken(:"})["ok"] is False
    assert handle_tool("lint_error_messages", {"source": "x=1", "min_length": 0})["ok"] is False
    assert handle_tool("lint_error_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "def f(x):\n    raise ValueError(f'Invalid value {x} given')\n"})
    assert main(["--tool", "lint_error_messages", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "lint_error_messages", "--args", "{bad"]) == 1
