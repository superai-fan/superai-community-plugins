"""Unit tests for table-schema-doc plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import table_schema_doc as mod  # noqa: E402

SAMPLE_SQL = """
CREATE TABLE users (
  id INT PRIMARY KEY COMMENT 'User ID',
  email VARCHAR(64) NOT NULL UNIQUE,
  active BOOLEAN DEFAULT true
);

CREATE TABLE orders (
  id INT PRIMARY KEY,
  user_id INT NOT NULL,
  total DECIMAL(10, 2) NOT NULL,
  FOREIGN KEY (user_id) REFERENCES users(id)
);
"""

SAMPLE_JSON_SCHEMA = json.dumps(
    {
        "title": "Invoice",
        "type": "object",
        "required": ["id", "status", "amount"],
        "$defs": {
            "Customer": {
                "type": "object",
                "properties": {"id": {"type": "integer"}, "name": {"type": "string"}},
            }
        },
        "properties": {
            "id": {"type": "integer"},
            "customer_id": {"$ref": "#/$defs/Customer"},
            "status": {"type": "string", "enum": ["draft", "paid"]},
            "amount": {"type": "number", "minimum": 0},
        },
    }
)


def test_generate_data_dictionary_sql() -> None:
    res = mod.handle_tool("generate_data_dictionary", {"schema": SAMPLE_SQL, "source_type": "auto"})
    assert res["ok"] is True
    data = res["result"]
    assert data["source_type"] == "sql"
    assert data["table_count"] == 2
    assert data["relationship_count"] == 1
    assert "## Table: `users`" in data["markdown"]
    assert "FK->users.id" in data["markdown"]


def test_generate_mermaid_er_sql_and_json_schema() -> None:
    res_sql = mod.handle_tool("generate_mermaid_er", {"schema": SAMPLE_SQL})
    assert res_sql["ok"] is True
    assert res_sql["result"]["mermaid"].startswith("erDiagram")
    assert 'users ||--o{ orders : "user_id"' in res_sql["result"]["mermaid"]

    res_js = mod.handle_tool("generate_mermaid_er", {"schema": SAMPLE_JSON_SCHEMA})
    assert res_js["ok"] is True
    assert 'Customer ||--o{ Invoice : "customer_id"' in res_js["result"]["mermaid"]


def test_validate_sample_rows_sql_constraints() -> None:
    rows = [
        {"id": 1, "email": "alice@example.com", "active": True},
        {"id": 1, "email": "a" * 80, "active": "yes"},
        {"id": 2, "email": None},
    ]
    res = mod.handle_tool("validate_sample_rows", {"schema": SAMPLE_SQL, "table": "users", "rows": rows})
    assert res["ok"] is True
    data = res["result"]
    assert data["valid"] is False
    msgs = " | ".join(i["error"] for i in data["issues"])
    assert "Duplicate primary key" in msgs
    assert "exceeds max 64" in msgs
    assert "Expected type BOOLEAN" in msgs
    assert "NOT NULL" in msgs


def test_validate_sample_rows_json_schema() -> None:
    ok_rows = [{"id": 1, "status": "paid", "amount": 99.5}]
    res_ok = mod.handle_tool("validate_sample_rows", {"schema": SAMPLE_JSON_SCHEMA, "rows": ok_rows})
    assert res_ok["ok"] is True
    assert res_ok["result"]["valid"] is True

    bad_rows = [{"id": 2, "status": "void", "amount": -5}]
    res_bad = mod.handle_tool("validate_sample_rows", {"schema": SAMPLE_JSON_SCHEMA, "rows": bad_rows})
    assert res_bad["ok"] is True
    assert res_bad["result"]["issue_count"] == 2


def test_error_handling() -> None:
    assert mod.handle_tool("bad_tool", {})["ok"] is False
    assert mod.handle_tool("generate_data_dictionary", {"schema": "NOT SQL"})["ok"] is False
    assert mod.handle_tool("generate_data_dictionary", {"schema": "{bad", "source_type": "json_schema"})["ok"] is False
    assert mod.handle_tool("validate_sample_rows", {"schema": SAMPLE_SQL, "table": "ghost", "rows": []})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    code = mod.main(["--tool", "generate_mermaid_er", "--args", json.dumps({"schema": SAMPLE_SQL})])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert "erDiagram" in out["result"]["mermaid"]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "table-schema-doc"
    assert manifest["category"] == "文档与渲染"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14
