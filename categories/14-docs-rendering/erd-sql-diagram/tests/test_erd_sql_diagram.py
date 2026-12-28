"""Unit tests for erd-sql-diagram plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.erd_sql_diagram import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    parse_sql_ddl,
    render_mermaid_erd,
    render_svg_erd,
    validate_sql_schema,
)

SAMPLE_SQL = """
-- Core schema
CREATE TABLE users (
  id BIGINT PRIMARY KEY,
  email VARCHAR(120) NOT NULL UNIQUE,
  display_name VARCHAR(80)
);

CREATE TABLE orders (
  id BIGINT PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id),
  total_cents INT NOT NULL
);

CREATE TABLE order_items (
  id BIGINT PRIMARY KEY,
  order_id BIGINT NOT NULL,
  sku VARCHAR(40) NOT NULL,
  CONSTRAINT fk_order FOREIGN KEY (order_id) REFERENCES orders(id)
);
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-erd-sql-diagram"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_sql_ddl",
        "validate_sql_schema",
        "render_mermaid_erd",
        "render_svg_erd",
    }


def test_parse_sql_ddl_tables_and_fks() -> None:
    parsed = parse_sql_ddl(SAMPLE_SQL)
    assert parsed["table_count"] == 3
    assert parsed["relationship_count"] == 2
    users = parsed["tables"][0]
    assert users["columns"][0]["pk"] is True
    assert users["columns"][1]["unique"] is True


def test_validate_sql_schema_valid() -> None:
    res = validate_sql_schema(SAMPLE_SQL)
    assert res["valid"] is True
    assert res["error_count"] == 0
    assert res["warning_count"] == 0


def test_validate_sql_schema_broken_fk_and_missing_pk() -> None:
    bad_sql = """
    CREATE TABLE logs (msg TEXT, ref_id INT REFERENCES ghost(id));
    CREATE TABLE logs (msg TEXT, msg TEXT);
    """
    res = validate_sql_schema(bad_sql)
    assert res["valid"] is False
    codes = {e["code"] for e in res["errors"]}
    assert "DUPLICATE_TABLE" in codes
    assert "DUPLICATE_COLUMN" in codes
    assert "BROKEN_FK_TABLE" in codes
    assert any(w["code"] == "MISSING_PRIMARY_KEY" for w in res["warnings"])


def test_render_mermaid_erd_output() -> None:
    out = render_mermaid_erd(SAMPLE_SQL)
    md = out["mermaid"]
    assert md.startswith("erDiagram")
    assert "users {" in md
    assert "orders }|--|| users" in md
    assert "order_items }|--|| orders" in md


def test_render_svg_erd_valid_xml_light_and_dark() -> None:
    light = render_svg_erd(SAMPLE_SQL, theme="light", title="Orders <ERD>")
    root = ET.fromstring(light["svg"])
    assert root.tag.endswith("svg")
    assert "Orders &lt;ERD&gt;" in light["svg"]

    dark = render_svg_erd(SAMPLE_SQL, theme="dark")
    ET.fromstring(dark["svg"])
    assert "#0b1120" in dark["svg"]


def test_render_svg_erd_invalid_theme_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_svg_erd(SAMPLE_SQL, theme="solarized")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("validate_sql_schema", {"sql": SAMPLE_SQL})
    assert out["valid"] is True
