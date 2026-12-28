"""Tests for superai-html-form-schema."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

SAMPLE_HTML = """
<form id="signup" method="post" action="/api/signup">
  <input name="email" type="email" required>
  <input name="code" type="text" minlength="4" maxlength="8" pattern="[A-Z0-9]+">
  <input name="age" type="number" min="18" max="120" required>
  <input name="agree" type="checkbox" required>
  <input name="plan" type="radio" value="free">
  <input name="plan" type="radio" value="pro">
  <select name="region" required>
    <option value="">Choose...</option>
    <option value="us">US</option>
    <option value="eu">EU</option>
  </select>
  <input name="avatar" type="file">
  <button type="submit">Send</button>
</form>
"""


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
    assert manifest["id"] == PLUGIN_ID == "superai-html-form-schema"
    assert manifest["slug"] == "html-form-schema"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_extract_html_forms() -> None:
    resp = handle_tool("extract_html_forms", {"html": SAMPLE_HTML})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["form_count"] == 1
    assert res["forms"][0]["method"] == "POST"
    assert len(res["forms"][0]["controls"]) == 8


def test_form_to_json_schema() -> None:
    resp = handle_tool("form_to_json_schema", {"html": SAMPLE_HTML})
    assert resp["ok"] is True
    schema = resp["result"]["schema"]
    assert set(schema["required"]) == {"email", "age", "agree", "region"}
    props = schema["properties"]
    assert props["email"]["format"] == "email"
    assert props["code"]["minLength"] == 4
    assert props["code"]["maxLength"] == 8
    assert props["code"]["pattern"] == "[A-Z0-9]+"
    assert props["age"]["minimum"] == 18 and props["age"]["maximum"] == 120
    assert props["agree"]["type"] == "boolean"
    assert props["plan"]["enum"] == ["free", "pro"]
    assert props["region"]["enum"] == ["us", "eu"]
    assert props["avatar"]["format"] == "binary"


def test_form_to_openapi_body_detects_multipart() -> None:
    resp = handle_tool("form_to_openapi_body", {"html": SAMPLE_HTML})
    assert resp["ok"] is True
    body = resp["result"]["requestBody"]
    assert body["required"] is True
    assert "multipart/form-data" in body["content"]


def test_validate_form_payload_pass_and_fail() -> None:
    ok_payload = {"email": "alice@example.com", "code": "AB12", "age": 25, "agree": True, "plan": "pro", "region": "us"}
    ok = handle_tool("validate_form_payload", {"html": SAMPLE_HTML, "payload": ok_payload})
    assert ok["ok"] is True
    assert ok["result"]["valid"] is True

    bad_payload = {"email": "not-an-email", "code": "bad", "age": 12, "agree": "yes", "region": "jp"}
    bad = handle_tool("validate_form_payload", {"html": SAMPLE_HTML, "payload": bad_payload})
    assert bad["ok"] is True
    assert bad["result"]["valid"] is False
    codes = {e["code"] for e in bad["result"]["errors"]}
    assert {"invalid_email", "below_min_length", "pattern_mismatch", "below_minimum", "type_mismatch", "invalid_enum"}.issubset(codes)


def test_form_schema_summary() -> None:
    resp = handle_tool("form_schema_summary", {"html": SAMPLE_HTML})
    assert resp["ok"] is True
    assert resp["result"]["field_count"] == 7
    assert resp["result"]["required_count"] == 4


def test_no_form_error_edge_case() -> None:
    resp = handle_tool("form_to_json_schema", {"html": "<div>No form</div>"})
    assert resp["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("extract_html_forms", {"html": 42})["ok"] is False
    assert handle_tool("form_to_json_schema", {"html": SAMPLE_HTML, "form_index": 5})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "form_schema_summary", "--args", json.dumps({"html": SAMPLE_HTML})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "form_schema_summary", "--args", "{bad"]) == 1
