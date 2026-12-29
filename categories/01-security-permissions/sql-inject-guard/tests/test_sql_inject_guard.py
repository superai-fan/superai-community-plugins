"""Tests for sql-inject-guard plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sql_inject_guard as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sql-inject-guard"
    assert manifest["slug"] == "sql-inject-guard"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_scan_safe_parameterized_python_passes() -> None:
    code = (
        "def find_user(cur, username):\n"
        "    sql = 'SELECT id FROM users WHERE username = ?'\n"
        "    cur.execute(sql, (username,))\n"
    )
    res = mod.scan_python_sql(code)
    assert res["verdict"] == "pass"
    assert res["safe_parameterized_calls"] == 1
    assert res["findings"] == []


def test_scan_flags_fstring_format_percent_concat() -> None:
    code = (
        "def bad(cur, name, email, role, uid):\n"
        "    cur.execute(f'SELECT id FROM users WHERE name = {name}')\n"
        "    cur.execute('SELECT id FROM users WHERE email = {}'.format(email))\n"
        "    cur.execute('SELECT id FROM users WHERE role = %s' % role)\n"
        "    q = 'DELETE FROM users WHERE id = ' + str(uid)\n"
        "    cur.execute(q)\n"
    )
    res = mod.scan_python_sql(code)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"SQL-FSTRING", "SQL-FORMAT", "SQL-PERCENT", "SQL-CONCAT"} <= ids


def test_scan_executescript_flagged() -> None:
    code = "def run(cur, stmt):\n    cur.executescript(f'SELECT 1; {stmt}')\n"
    res = mod.scan_python_sql(code)
    assert any(f["rule_id"] == "SQL-EXECUTESCRIPT" for f in res["findings"])


def test_scan_sql_snippets() -> None:
    res = mod.scan_sql_snippets([
        "SELECT * FROM orders WHERE id = {oid} ORDER BY {col}",
        "SELECT id FROM orders; DROP TABLE tmp",
    ])
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"SQL-FORMAT", "SQL-DYNAMIC-CLAUSE", "SQL-SELECT-STAR", "SQL-MULTI-STATEMENT"} <= ids


def test_suggest_parameterized_styles() -> None:
    q = "SELECT id FROM users WHERE email = '{email}' AND status = '{status}'"
    qm = mod.suggest_parameterized(q, style="qmark")
    assert qm["rewritten_sql"] == "SELECT id FROM users WHERE email = ? AND status = ?"
    assert qm["parameters"] == ["email", "status"]

    named = mod.suggest_parameterized(q, style="named")
    assert ":email" in named["rewritten_sql"] and ":status" in named["rewritten_sql"]


def test_audit_query_builders_and_explain() -> None:
    files = {
        "safe_repo.py": "def get(c, x):\n    c.execute('SELECT id FROM t WHERE id = ?', (x,))\n",
        "bad_repo.py": "def get(c, x):\n    c.execute(f'SELECT id FROM t WHERE id = {x}')\n",
    }
    res = mod.audit_query_builders(files)
    assert res["files_scanned"] == 2
    assert res["verdict"] == "block"
    assert res["file_summary"]["safe_repo.py"]["verdict"] == "pass"

    out = mod.handle_tool("explain_rules", {})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["rule_count"] >= 6


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("scan_python_sql", {"code": "def broken(:"})["ok"] is False
    assert mod.handle_tool("suggest_parameterized", {"query": "SELECT 1", "style": "invalid"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "explain_rules", "--args", "{}"]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["rule_count"] >= 6
    assert mod.main(["--tool", "scan_python_sql", "--args", "{bad"]) == 2
