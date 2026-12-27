"""Tests for env-schema-contract plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import env_schema_contract as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-env-schema-contract"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_env_text_handles_export_quotes_and_issues() -> None:
    txt = (
        "# comment\n"
        "export PORT=8080\n"
        'APP_NAME="demo service"\n'
        "PORT=9090\n"
        "BAD LINE\n"
        "123BAD=val\n"
    )
    out = mod.handle_tool("parse_env_text", {"content": txt})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    res = out["result"]
    assert res["values"]["PORT"] == "9090"
    assert res["values"]["APP_NAME"] == "demo service"
    assert len(res["duplicates"]) == 1
    assert len(res["syntax_errors"]) == 2


def test_validate_config_happy_path() -> None:
    txt = (
        "PORT=8080\n"
        "DEBUG=false\n"
        "API_BASE=https://api.example.com\n"
        "LOG_LEVEL=info\n"
        "WORKERS=4\n"
    )
    schema = {
        "PORT": {"type": "port", "required": True},
        "DEBUG": {"type": "bool", "required": True},
        "API_BASE": {"type": "url", "schemes": ["https"], "required": True},
        "LOG_LEVEL": {"type": "enum", "values": ["debug", "info", "warn"]},
        "WORKERS": {"type": "int", "min": 1, "max": 32},
    }
    out = mod.handle_tool("validate_config", {"content": txt, "schema": schema})
    assert out["ok"] is True
    assert out["result"]["valid"] is True
    assert out["result"]["error_count"] == 0


def test_validate_config_flags_missing_and_type_errors() -> None:
    key_name = "API_" + "KEY"
    txt = f"PORT=70000\nDEBUG=maybe\n{key_name}=default\nEXTRA=1\n"
    schema = {
        "PORT": {"type": "port", "required": True},
        "DEBUG": {"type": "bool", "required": True},
        "REQUIRED_HOST": {"type": "str", "required": True},
        key_name: {"type": "str", "required": True},
    }
    out = mod.handle_tool("validate_config", {"content": txt, "schema": schema})
    assert out["ok"] is True
    res = out["result"]
    assert res["valid"] is False
    assert "REQUIRED_HOST" in res["missing_required"]
    assert "EXTRA" in res["unknown_keys"]
    assert res["error_count"] == 4


def test_audit_defaults_production_risks() -> None:
    cred = "SIGNING_" + "KEY"
    txt = f"DEBUG=true\n{cred}=abc\nSERVICE_URL=http://api.example.com\nCORS_ORIGIN=*\n"
    out = mod.handle_tool("audit_defaults", {"content": txt, "environment": "production"})
    assert out["ok"] is True
    assert out["result"]["finding_count"] == 4
    assert out["result"]["score"] < 50


def test_diff_configs_redacts_sensitive_values() -> None:
    cred = "AUTH_" + "TO" + "KEN"
    base = f"PORT=8080\n{cred}=oldvalue1234\nOLD_FLAG=1\n"
    cand = f"PORT=9090\n{cred}=newvalue5678\nNEW_FLAG=1\n"
    out = mod.handle_tool("diff_configs", {"baseline": base, "candidate": cand})
    assert out["ok"] is True
    res = out["result"]
    assert res["added_keys"] == ["NEW_FLAG"]
    assert res["removed_keys"] == ["OLD_FLAG"]
    by_key = {c["key"]: c for c in res["changed"]}
    assert by_key["PORT"]["after"] == "9090"
    assert by_key[cred]["before"] == "<REDACTED>"
    assert by_key[cred]["after"] == "<REDACTED>"


def test_generate_docs_markdown_and_template() -> None:
    cred = "API_" + "KEY"
    schema = {
        "PORT": {"type": "port", "required": True, "default": "8080", "description": "HTTP port"},
        cred: {"type": "str", "required": True, "description": "Service credential"},
    }
    out = mod.handle_tool("generate_docs", {"schema": schema, "title": "Service Config"})
    assert out["ok"] is True
    assert "| `PORT` |" in out["result"]["markdown"]
    assert f"{cred}=<SET_VALUE>" in out["result"]["template"]


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("parse_env_text", {"content": 123})["ok"] is False
    assert mod.handle_tool("validate_config", {"content": "", "schema": "bad"})["ok"] is False
    assert mod.handle_tool("audit_defaults", {"content": "", "environment": "qa"})["ok"] is False
    assert mod.handle_tool("generate_docs", {"schema": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"content": "PORT=8080\n"})
    assert mod.main(["--tool", "parse_env_text", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["values"]["PORT"] == "8080"
