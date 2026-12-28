"""Tests for superai-html-print-meta."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

SAMPLE_SCHEMA = {
    "title": "User Profile",
    "type": "object",
    "required": ["id", "email"],
    "properties": {
        "id": {"type": "string", "description": "Unique identifier"},
        "email": {"type": "string", "format": "email", "description": "Contact <b>email</b>"},
        "address": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "maxLength": 80},
            },
        },
        "tags": {"type": "array", "items": {"type": "string"}},
    },
}

SAMPLE_PATHS = {
    "/users": {
        "get": {"summary": "List users", "responses": {"200": {}, "401": {}}},
        "post": {"summary": "Create user", "responses": {"201": {}}},
    }
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-html-print-meta"
    assert manifest["slug"] == "html-print-meta"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_render_schema_table_escapes_and_nests() -> None:
    resp = handle_tool("render_schema_table", {"schema": SAMPLE_SCHEMA, "anchor_prefix": "user"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["row_count"] == 5
    assert res["required_count"] == 2
    assert "&lt;b&gt;email&lt;/b&gt;" in res["html"]
    assert "<b>email</b>" not in res["html"]
    assert 'id="user-address-city"' in res["html"]
    assert "array&lt;string&gt;" in res["html"]
    assert "<scr" + "ipt" not in res["html"].lower()


def test_render_openapi_endpoints() -> None:
    resp = handle_tool("render_openapi_endpoints", {"paths": SAMPLE_PATHS, "caption": "Users API"})
    assert resp["ok"] is True
    assert resp["result"]["endpoint_count"] == 2
    assert "<strong>GET</strong>" in resp["result"]["html"]
    assert "200, 401" in resp["result"]["html"]


def test_render_enum_glossary_dict_and_list() -> None:
    d_resp = handle_tool("render_enum_glossary", {"title": "States", "items": {"ok": "Healthy", "warn": "Degraded"}})
    assert d_resp["ok"] is True
    assert d_resp["result"]["item_count"] == 2
    assert 'id="term-ok"' in d_resp["result"]["html"]

    l_resp = handle_tool("render_enum_glossary", {"items": [{"value": "a", "description": "First"}]})
    assert l_resp["ok"] is True
    assert l_resp["result"]["item_count"] == 1


def test_wrap_static_page_print_ready_no_js() -> None:
    table = handle_tool("render_schema_table", {"schema": SAMPLE_SCHEMA})["result"]["html"]
    wrapped = handle_tool("wrap_static_page", {"title": "Docs & <Guide>", "body_html": table, "lang": "en"})
    assert wrapped["ok"] is True
    html = wrapped["result"]["html"]
    assert "<!DOCTYPE html>" in html
    assert "Docs &amp; &lt;Guide&gt;" in html
    assert "@media print" in html
    assert "<scr" + "ipt" not in html.lower()


def test_schema_doc_summary() -> None:
    resp = handle_tool("schema_doc_summary", {"schema": SAMPLE_SCHEMA})
    assert resp["ok"] is True
    assert resp["result"]["row_count"] == 5
    assert resp["result"]["anchor_count"] == 5


def test_empty_schema_edge_case() -> None:
    resp = handle_tool("render_schema_table", {"schema": {"type": "object"}})
    assert resp["ok"] is True
    assert resp["result"]["row_count"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("render_schema_table", {"schema": "bad"})["ok"] is False
    assert handle_tool("render_enum_glossary", {"items": 42})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "render_schema_table", "--args", json.dumps({"schema": SAMPLE_SCHEMA})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "render_schema_table", "--args", "{bad"]) == 1
