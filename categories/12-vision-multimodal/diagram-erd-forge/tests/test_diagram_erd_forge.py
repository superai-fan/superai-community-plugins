"""Tests for diagram-erd-forge plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import diagram_erd_forge as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

SAMPLE_DDL = """
CREATE TABLE users (
    id INT PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL
);
CREATE TABLE posts (
    id INT PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(id),
    title VARCHAR(200) NOT NULL
);
CREATE TABLE tags (
    id INT PRIMARY KEY,
    name VARCHAR(64) NOT NULL
);
"""


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-diagram-erd-forge"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_ddl_tables_and_table_level_fk() -> None:
    ddl = """
    CREATE TABLE orgs (id INT PRIMARY KEY, name TEXT);
    CREATE TABLE members (
        id INT,
        org_id INT,
        PRIMARY KEY (id),
        FOREIGN KEY (org_id) REFERENCES orgs(id)
    );
    """
    res = mod.parse_ddl(ddl)
    assert len(res["tables"]) == 2
    assert len(res["relations"]) == 1
    assert res["relations"][0]["from_table"] == "members"
    assert res["relations"][0]["to_table"] == "orgs"
    member_cols = {c["name"]: c for c in res["tables"][1]["columns"]}
    assert member_cols["id"]["pk"] is True
    assert member_cols["org_id"]["fk"] is True


def test_validate_schema_orphan_and_errors() -> None:
    res = mod.validate_schema(ddl=SAMPLE_DDL)
    assert res["valid"] is True
    assert res["orphan_tables"] == ["tags"]

    bad_tables = [
        {"name": "orders", "columns": [{"name": "user_id", "type": "text", "references": "missing.id"}]},
        {"name": "users", "columns": [{"name": "id", "type": "int", "pk": True}]},
        {"name": "invoices", "columns": [{"name": "uid", "type": "text", "pk": True, "references": "users.id"}]},
    ]
    bad = mod.validate_schema(tables=bad_tables)
    assert bad["valid"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert "dangling_fk_target" in codes
    assert "missing_primary_key" in codes
    assert "fk_type_mismatch" in codes


def test_compute_layout_grid_and_edges() -> None:
    layout = mod.compute_layout(ddl=SAMPLE_DDL, columns=2)
    assert layout["grid_columns"] == 2
    assert len(layout["nodes"]) == 3
    assert len(layout["edges"]) == 1
    assert layout["width"] > 0 and layout["height"] > 0


def test_render_mermaid_erd() -> None:
    res = mod.render_mermaid_erd(ddl=SAMPLE_DDL, title="Blog Schema")
    assert res["format"] == "mermaid"
    text = res["mermaid"]
    assert "erDiagram" in text
    assert "users ||--o{ posts" in text
    assert "PK" in text and "FK" in text


def test_render_svg_erd_light_and_dark_xml_safe() -> None:
    res = mod.render_svg_erd(ddl=SAMPLE_DDL, title="Blog <ERD>", theme="dark")
    assert res["format"] == "svg"
    assert res["accessible"] is True
    assert "&lt;ERD&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])

    light = mod.render_svg_erd(ddl=SAMPLE_DDL, theme="light", columns=3)
    ET.fromstring(light["svg"])


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_ddl", {"ddl": "SELECT 1;"})["ok"] is False
    assert mod.handle_tool("validate_schema", {})["ok"] is False
    assert mod.handle_tool("render_svg_erd", {"ddl": SAMPLE_DDL, "theme": "neon"})["ok"] is False

    ok = mod.handle_tool("parse_ddl", {"ddl": SAMPLE_DDL})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "parse_ddl"


def test_cli_list_and_render(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"ddl": SAMPLE_DDL})
    assert mod.main(["--tool", "render_mermaid_erd", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "erDiagram" in out["result"]["mermaid"]
