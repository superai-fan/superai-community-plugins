"""Unit tests for env-config-diff."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import env_config_diff as mod  # noqa: E402


def test_diff_json_detects_missing_extra_type_and_drift() -> None:
    base = json.dumps({"app": {"port": 8080, "mode": "dev", "keep": True}, "removed": 1})
    target = json.dumps({"app": {"port": "8080", "mode": "prod", "keep": True}, "added": "x"})
    resp = mod.handle_tool("diff_configs", {"base_text": base, "target_text": target})
    assert resp["ok"] is True
    data = resp["result"]
    assert data["in_sync"] is False
    assert data["summary"] == {"missing": 1, "extra": 1, "type_mismatches": 1, "drift": 1, "unchanged": 1}
    assert data["type_mismatches"][0]["key"] == "app.port"
    assert data["drift"][0]["key"] == "app.mode"


def test_secret_masking_hides_credentials_and_token_prefixes() -> None:
    tok_old = "sk" + "-" + "1" * 28
    tok_new = "sk" + "-" + "2" * 28
    base = f"API_TOKEN={tok_old}\nDB_NAME=app\nCUSTOM_VAL={tok_old}\n"
    target = f"API_TOKEN={tok_new}\nDB_NAME=app\nCUSTOM_VAL={tok_new}\n"
    resp = mod.handle_tool("diff_configs", {"base_text": base, "target_text": target})
    assert resp["ok"] is True
    dumped = json.dumps(resp["result"])
    assert tok_old not in dumped
    assert tok_new not in dumped
    assert "***REDACTED***" in dumped
    assert len(resp["result"]["drift"]) == 2


def test_parse_toml_and_ini_formats() -> None:
    toml_txt = '[server]\nhost = "localhost"\nport = 8000\nenabled = true\n'
    ini_txt = "[server]\nhost = localhost\nport = 8000\n"
    t_res = mod.handle_tool("parse_config_text", {"text": toml_txt})
    i_res = mod.handle_tool("parse_config_text", {"text": ini_txt, "format": "ini"})
    assert t_res["ok"] is True and t_res["result"]["format"] == "toml"
    assert t_res["result"]["values"]["server.port"] == 8000
    assert i_res["ok"] is True and i_res["result"]["format"] == "ini"
    assert i_res["result"]["values"]["server.host"] == "localhost"


def test_cross_format_kv_with_export_and_comments() -> None:
    kv_base = "# comment\nexport HOST=\"localhost\"\nPORT=3000 # default\n"
    kv_target = "HOST=localhost\nPORT=3000\n"
    resp = mod.handle_tool("diff_configs", {"base_text": kv_base, "target_text": kv_target})
    assert resp["ok"] is True
    assert resp["result"]["in_sync"] is True
    assert resp["result"]["summary"]["unchanged"] == 2


def test_audit_config_template() -> None:
    tpl = "HOST=localhost\nPORT=8080\nAPI_KEY=<YOUR_KEY>\nLOG_LEVEL=info\n"
    actual = "HOST=localhost\nPORT=\nAPI_KEY=CHANGE_ME\n"
    resp = mod.handle_tool("audit_config_template", {"template_text": tpl, "target_text": actual})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["ready"] is False
    assert res["missing_keys"] == ["LOG_LEVEL"]
    assert res["blank_keys"] == ["PORT"]
    assert res["placeholder_keys"] == ["API_KEY"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("diff_configs", {"base_text": "A=1"})["ok"] is False
    assert mod.handle_tool("parse_config_text", {"text": "A=1", "format": "xml"})["ok"] is False
    assert mod.handle_tool("parse_config_text", {"text": "bad line without eq", "format": "kv"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    assert mod.main(["--tool", "parse_config_text", "--args", '{"text":"A=1\\nB=2"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["key_count"] == 2


def test_manifest_schema_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "env-config-diff"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
