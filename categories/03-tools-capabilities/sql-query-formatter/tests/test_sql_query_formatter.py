"""Tests for sql-query-formatter plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sql_query_formatter as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sql-query-formatter"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_tokenize_preserves_strings_params_and_comments() -> None:
    sql = "SELECT 'a''b' AS txt, :uid -- note\nFROM users /* blk */ WHERE id = $1;"
    toks = mod.tokenize_sql(sql)
    types = [t["type"] for t in toks]
    assert "STRING" in types
    assert "PARAM" in types
    assert "LINE_COMMENT" in types
    assert "BLOCK_COMMENT" in types


def test_format_sql_upper_and_lower_with_cte_join_case() -> None:
    sql = (
        "with active as (select id, name from users where active = 1) "
        "select a.id, case when a.name = 'x' then 1 else 0 end as flag "
        "from active a left join orders o on a.id = o.user_id -- trailing\n"
        "order by a.id desc;"
    )
    res_up = mod.format_sql(sql, keyword_case="upper", indent_size=2)
    assert "WITH active AS" in res_up["formatted"] or "WITH active" in res_up["formatted"]
    assert "LEFT JOIN orders o" in res_up["formatted"]
    assert "CASE" in res_up["formatted"] and "WHEN" in res_up["formatted"] and "END" in res_up["formatted"]
    assert "-- trailing" in res_up["formatted"]

    res_low = mod.format_sql("SELECT a, b FROM t WHERE a = 1", keyword_case="lower", comma_style="leading")
    assert res_low["formatted"].startswith("select a")
    assert ", b" in res_low["formatted"]


def test_minify_sql_preserves_literals_and_handles_comments() -> None:
    sql = "SELECT  'hello   world',  a  -- drop me\nFROM   t   /* keep */  WHERE  b = 1;"
    m1 = mod.minify_sql(sql, keep_block_comments=False)
    assert "'hello   world'" in m1["minified"]
    assert "drop me" not in m1["minified"]
    assert "keep" not in m1["minified"]
    assert m1["saved_bytes"] > 0

    m2 = mod.minify_sql(sql, keep_block_comments=True)
    assert "/* keep */" in m2["minified"]


def test_lint_sql_anti_patterns() -> None:
    sql = (
        "SELECT * FROM a, b WHERE a.name LIKE '%foo' LIMIT 10; "
        "DELETE FROM users; "
        "SELECT x.id FROM (SELECT id FROM items);"
    )
    res = mod.lint_sql(sql, dialect="ansi")
    rules = {f["rule"] for f in res["findings"]}
    assert "no-select-star" in rules
    assert "implicit-cross-join" in rules
    assert "leading-wildcard-like" in rules
    assert "limit-without-order" in rules
    assert "missing-where" in rules
    assert "unaliased-subquery" in rules
    assert res["valid"] is False


def test_lint_sql_dialect_postgres_mysql_sqlite() -> None:
    pg = mod.lint_sql("SELECT `id`, IFNULL(a, 0) FROM t LIMIT 5, 10;", dialect="postgres")
    pg_rules = {f["rule"] for f in pg["findings"]}
    assert {"dialect-backtick", "dialect-ifnull", "dialect-limit-comma"}.issubset(pg_rules)

    my = mod.lint_sql("SELECT id::text FROM t WHERE name ILIKE 'a%' RETURNING id;", dialect="mysql")
    my_rules = {f["rule"] for f in my["findings"]}
    assert {"dialect-pg-cast", "dialect-ilike", "dialect-returning"}.issubset(my_rules)

    sq = mod.lint_sql("TRUNCATE TABLE logs;", dialect="sqlite")
    assert any(f["rule"] == "dialect-truncate" for f in sq["findings"])


def test_extract_references_separates_ctes_and_tables() -> None:
    sql = (
        "WITH recent AS (SELECT user_id, total FROM public.orders WHERE total > 10) "
        "SELECT u.id, r.total FROM users u INNER JOIN recent r ON u.id = r.user_id;"
    )
    res = mod.extract_references(sql)
    assert res["ctes"] == ["recent"]
    assert res["table_names"] == ["public.orders", "users"]
    assert "u.id" in res["qualified_columns"]
    assert "r.total" in res["qualified_columns"]
    assert res["joins"] == ["INNER"]


def test_error_handling_and_handle_tool_envelope() -> None:
    assert mod.handle_tool("format_sql", {"sql": "SELECT 1", "keyword_case": "camel"})["ok"] is False
    assert mod.handle_tool("format_sql", {"sql": "SELECT 1", "indent_size": 99})["ok"] is False
    assert mod.handle_tool("lint_sql", {"sql": "SELECT 1", "dialect": "oracle"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("extract_references", {"sql": "SELECT a.x FROM items a"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "extract_references"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"sql": "select id from users where id = 1"})
    assert mod.main(["--tool", "format_sql", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "SELECT id" in out["result"]["formatted"]
