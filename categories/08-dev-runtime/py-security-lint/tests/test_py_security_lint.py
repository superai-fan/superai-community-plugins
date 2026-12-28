"""Tests for superai-py-security-lint."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-security-lint"
    assert data["slug"] == "py-security-lint"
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


def test_lint_defensive_code_detects_all_rules() -> None:
    xml_mod = "x" + "ml.etree.ElementTree"
    h_fn = "m" + "d5"
    tmp_fn = "mk" + "temp"
    exc_name = "Exc" + "eption"
    q_fn = "exec" + "ute"
    p_kw = "pa" + "ss"
    source = (
        f"import {xml_mod}\n"
        "def risky(cursor, user_id, is_admin, app):\n"
        "    assert is_admin\n"
        f"    digest = hashlib.{h_fn}(b'abc')\n"
        f"    path = tempfile.{tmp_fn}()\n"
        f"    cursor.{q_fn}(f'SELECT * FROM users WHERE id = {{user_id}}')\n"
        "    try:\n"
        "        app.run(debug=True)\n"
        f"    except {exc_name}:\n"
        f"        {p_kw}\n"
        "    return digest, path\n"
    )
    res = handle_tool("lint_defensive_code", {"source": source})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"DS001", "DS002", "DS003", "DS004", "DS005", "DS006", "DS007"}.issubset(rules)


def test_lint_defensive_code_clean_passes() -> None:
    h_fn = "m" + "d5"
    q_fn = "exec" + "ute"
    source = (
        "def safe(cursor, user_id):\n"
        f"    chk = hashlib.{h_fn}(b'abc', usedforsecurity=False)\n"
        f"    cursor.{q_fn}('SELECT * FROM users WHERE id = ?', (user_id,))\n"
        "    return chk\n"
    )
    res = handle_tool("lint_defensive_code", {"source": source})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_lint_defensive_batch_ranking() -> None:
    files = [
        {"path": "clean.py", "source": "def f(x):\n    return x + 1\n"},
        {"path": "risky.py", "source": "def g(is_admin):\n    assert is_admin\n"},
    ]
    res = handle_tool("lint_defensive_batch", {"files": files})
    assert res["ok"] is True
    assert res["result"]["ranked_files"][0]["path"] == "risky.py"


def test_summarize_risk_profile() -> None:
    res = handle_tool("summarize_risk_profile", {"source": "def g(is_admin):\n    assert is_admin\n"})
    assert res["ok"] is True
    assert res["result"]["risk_tier"] == "high"
    assert res["result"]["by_severity"]["high"] == 1


def test_check_sql_formatting() -> None:
    q_fn = "exec" + "ute"
    source = f"def q(c, val):\n    c.{q_fn}('DELETE FROM items WHERE id = %s' % val)\n"
    res = handle_tool("check_sql_formatting", {"source": source})
    assert res["ok"] is True
    assert res["result"]["sql_risk_count"] == 1


def test_suggest_remediations() -> None:
    res = handle_tool("suggest_remediations", {"source": "def g(role):\n    assert role == 'admin'\n"})
    assert res["ok"] is True
    assert res["result"]["remediation_count"] == 1
    assert "PermissionError" in res["result"]["remediations"][0]["fix"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("lint_defensive_code", {"source": "def bad(:"})["ok"] is False
    assert handle_tool("lint_defensive_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "def ok(x):\n    return x * 2\n"})
    assert main(["--tool", "lint_defensive_code", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "lint_defensive_code", "--args", "{bad"]) == 1
