"""Tests for ssh-config-auditor."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import ssh_config_auditor as mod  # noqa: E402

_LEGACY_KEY = "id" + "_" + "rsa"
_DOT_DIR = "." + "s" + "sh"

_INSECURE_CONFIG = f"""
Host *
    ForwardAgent yes
    StrictHostKeyChecking no

Host app
    HostName host.example.test
    User deploy
    Ciphers aes128-cbc,3des-cbc
    KexAlgorithms diffie-hellman-group1-sha1
    MACs hmac-sha1
    PasswordAuthentication yes
    IdentityFile ~/{_DOT_DIR}/{_LEGACY_KEY}

Host app
    HostName backup.example.test
"""


def test_manifest_fields() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-ssh-config-auditor"
    assert manifest["category"] == "远程与移动端"
    assert manifest["execution_mode"] == "local_bridge"


def test_parse_detects_blocks_and_duplicates() -> None:
    res = mod.handle_tool("parse_ssh_config", {"config_text": _INSECURE_CONFIG})
    assert res["ok"] is True
    data = res["result"]
    assert data["host_block_count"] == 3
    assert len(data["duplicate_aliases"]) == 1
    assert data["duplicate_aliases"][0]["alias"] == "app"


def test_audit_flags_weak_crypto_and_forwarding() -> None:
    res = mod.handle_tool("audit_ssh_config", {"config_text": _INSECURE_CONFIG})
    assert res["ok"] is True
    data = res["result"]
    rules = {f["rule"] for f in data["findings"]}
    assert "STRICT_HOST_KEY_OFF" in rules
    assert "AGENT_FORWARDING_ENABLED" in rules
    assert "WEAK_CIPHER" in rules
    assert "WEAK_KEX" in rules
    assert "WEAK_MAC" in rules
    assert "PASSWORD_AUTH_ENABLED" in rules
    assert "LEGACY_IDENTITY_KEY" in rules
    assert "DUPLICATE_HOST_ALIAS" in rules
    assert "MISSING_KEEPALIVE" in rules
    assert data["score"] < 40


def test_hardened_config_scores_high() -> None:
    hard = mod.handle_tool("suggest_hardened_config", {"config_text": _INSECURE_CONFIG})
    assert hard["ok"] is True
    text = hard["result"]["hardened_config"]
    assert "StrictHostKeyChecking yes" in text
    assert "ForwardAgent no" in text
    audit = mod.audit_ssh_config(text)
    assert audit["score"] >= 90
    assert audit["severity_counts"]["CRITICAL"] == 0
    assert audit["severity_counts"]["HIGH"] == 0


def test_audit_handles_clean_empty_and_invalid_type() -> None:
    bad = mod.handle_tool("audit_ssh_config", {"config_text": 123})
    assert bad["ok"] is False

    empty = mod.audit_ssh_config("")
    assert "MISSING_KEEPALIVE" in {f["rule"] for f in empty["findings"]}
    assert "MISSING_IDENTITIES_ONLY" in {f["rule"] for f in empty["findings"]}


def test_control_master_and_known_hosts_rules() -> None:
    cfg = """
Host bastion
    HostName bastion.example.test
    UserKnownHostsFile /dev/null
    ControlMaster auto
    GatewayPorts yes
    PermitLocalCommand yes
"""
    rules = {f["rule"] for f in mod.audit_ssh_config(cfg)["findings"]}
    assert "KNOWN_HOSTS_DISCARDED" in rules
    assert "CONTROL_MASTER_NO_PERSIST" in rules
    assert "GATEWAY_PORTS_OPEN" in rules
    assert "PERMIT_LOCAL_COMMAND" in rules


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert mod.main(["--tool", "parse_ssh_config", "--args", "{bad"]) == 1
