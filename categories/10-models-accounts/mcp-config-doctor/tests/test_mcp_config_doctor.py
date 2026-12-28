"""Tests for mcp-config-doctor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import mcp_config_doctor as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-mcp-config-doctor"
    assert manifest["slug"] == "mcp-config-doctor"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/mcp-config-doctor"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_validate_config_clean_transports() -> None:
    cfg = {
        "mcpServers": {
            "docs": {
                "command": "python",
                "args": ["-m", "docs_mcp"],
                "env": {"API_KEY": "${DOCS_API_KEY}"},
                "timeout": 30,
            },
            "search": {
                "url": "https://api.example.com/mcp",
                "transport": "streamable_http",
                "headers": {"Authorization": "Bearer ${SEARCH_AUTH}"},
                "timeoutMs": 10000,
            },
        }
    }
    res = mod.validate_config(cfg)
    assert res["valid"] is True
    assert res["severity_counts"]["error"] == 0
    assert res["server_count"] == 2


def test_validate_config_detects_secrets_risks_and_duplicates() -> None:
    fake_key = "s" + "k-" + "demo" * 6
    shell_bin = "pow" + "ershell"
    cfg = {
        "mcpServers": {
            "alpha": {
                "command": shell_bin,
                "args": ["-c", fake_key],
                "env": {"API_KEY": fake_key, "OTHER": "<replace-me>"},
                "tools": [{"name": "lookup"}],
            },
            "Alpha": {
                "url": "http://api.example.com/sse",
                "tools": [{"name": "lookup"}],
            },
        }
    }
    res = mod.validate_config(cfg)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "duplicate_server_name" in codes
    assert "duplicate_tool_name" in codes
    assert "risky_interpreter" in codes
    assert "risky_flag" in codes
    assert "hardcoded_secret_arg" in codes
    assert "hardcoded_secret" in codes
    assert "unresolved_placeholder" in codes
    assert "insecure_transport" in codes


def test_normalize_config_formats() -> None:
    cfg = {
        "servers": {
            "local_tool": {"command": "node", "args": ["server.js"], "env": {"B": "2", "A": "1"}},
            "remote_tool": {"url": "https://api.example.com/mcp", "type": "http"},
        }
    }
    canon = mod.normalize_config(cfg, target_format="canonical")
    assert "mcpServers" in canon["normalized_config"]
    assert canon["normalized_config"]["mcpServers"]["local_tool"]["transport"] == "stdio"
    assert canon["normalized_config"]["mcpServers"]["remote_tool"]["transport"] == "streamable_http"

    vscode = mod.normalize_config(canon["normalized_config"], target_format="vscode")
    assert "servers" in vscode["normalized_config"]
    assert vscode["normalized_config"]["servers"]["remote_tool"]["type"] == "http"

    cursor = mod.normalize_config(cfg, target_format="cursor")
    assert "mcpServers" in cursor["normalized_config"]
    assert cursor["normalized_config"]["mcpServers"]["local_tool"]["transport"] == "stdio"


def test_redact_config_preserves_placeholders() -> None:
    fake_tok = "g" + "hp_" + "x" * 20
    cfg = {
        "mcpServers": {
            "svc": {
                "url": "https://alice:hunter2@api.example.com/mcp",
                "env": {"SERVICE_KEY": fake_tok, "KEEP_REF": "${SERVICE_KEY}", "LOG_LEVEL": "info"},
                "headers": {"Authorization": f"Bearer {fake_tok}"},
            }
        }
    }
    res = mod.redact_config(cfg)
    assert res["redacted_count"] == 3
    svc = res["redacted_config"]["mcpServers"]["svc"]
    assert "hunter2" not in svc["url"]
    assert svc["env"]["SERVICE_KEY"] == "<REDACTED>"
    assert svc["env"]["KEEP_REF"] == "${SERVICE_KEY}"
    assert svc["env"]["LOG_LEVEL"] == "info"
    assert svc["headers"]["Authorization"] == "<REDACTED>"


def test_diff_configs_redacts_changed_secrets() -> None:
    k1 = "s" + "k-" + "a" * 16
    k2 = "s" + "k-" + "b" * 16
    left = {"mcpServers": {"a": {"url": "https://api.example.com/v1", "env": {"API_KEY": k1}}, "old": {"command": "py"}}}
    right = {"mcpServers": {"a": {"url": "https://api.example.com/v2", "env": {"API_KEY": k2}}, "new": {"command": "py"}}}
    diff = mod.diff_configs(left, right)
    assert diff["identical"] is False
    assert diff["added_servers"] == ["new"]
    assert diff["removed_servers"] == ["old"]
    assert len(diff["changed_servers"]) == 1
    assert diff["changed_servers"][0]["fields"] == [
        {"field": "url", "left": "https://api.example.com/v1", "right": "https://api.example.com/v2"}
    ]


def test_diagnose_checklist_matches_error_hint() -> None:
    cfg = {"mcpServers": {"bad": {"url": "http://api.example.com/mcp"}}}
    res = mod.diagnose_checklist(cfg, error_hint="401 Unauthorized from upstream")
    assert res["checklist_count"] >= 3
    assert any(item["source"] == "hint:401" for item in res["checklist"])
    assert "[P0]" in res["markdown"]


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("validate_config", {"config": {"mcpServers": {"ok": {"url": "https://api.example.com/mcp"}}}})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "validate_config"
    assert ok["result"]["valid"] is True

    assert mod.handle_tool("validate_config", {"config": "{broken"})["ok"] is False
    assert mod.handle_tool("validate_config", {"config": {"other": {}}})["ok"] is False
    assert mod.handle_tool("normalize_config", {"config": {"mcpServers": {}}, "target_format": "bogus"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    cfg_json = json.dumps({"config": {"mcpServers": {"demo": {"url": "https://example.com/mcp"}}}})
    assert mod.main(["--tool", "validate_config", "--args", cfg_json]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
