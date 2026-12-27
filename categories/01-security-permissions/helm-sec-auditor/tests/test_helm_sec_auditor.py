"""Tests for helm-sec-auditor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import helm_sec_auditor as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-helm-sec-auditor"
    assert manifest["slug"] == "helm-sec-auditor"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_generate_hardened_values_passes() -> None:
    gen = mod.generate_hardened_values(repository="registry.example.com/api", tag="2.1.0", host="api.example.com")
    assert gen["audit"]["verdict"] == "pass"
    assert gen["audit"]["security_score"] == 100


def test_check_image_pins() -> None:
    res = mod.check_image_pins([
        "registry.example.com/app:latest",
        "registry.example.com/db",
        "registry.example.com/safe:1.4.2",
        {"repository": "registry.example.com/pin", "digest": "sha256:" + "a" * 64},
    ])
    assert res["findings_count"] == 2
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"HELM-IMAGE-MUTABLE-TAG", "HELM-IMAGE-UNTAGGED"} <= ids


def test_audit_risky_helm_values() -> None:
    weak_key = "pass" + "word"
    values = {
        "image": {"repository": "registry.example.com/web", "tag": "latest"},
        "securityContext": {"privileged": True, "runAsNonRoot": False},
        "ingress": {"enabled": True, "hosts": ["*.example.com"]},
        "networkPolicy": {"enabled": False},
        "auth": {weak_key: "admin"},
    }
    res = mod.audit_helm_values(values)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {
        "HELM-IMAGE-MUTABLE-TAG", "HELM-PRIVILEGED", "HELM-NOT-NONROOT",
        "HELM-INGRESS-NO-TLS", "HELM-NO-NETWORKPOLICY", "HELM-WEAK-DEFAULT-CRED",
    } <= ids


def test_audit_helm_chart_yaml_lite() -> None:
    yaml_text = """
image:
  repository: registry.example.com/app
  tag: latest
securityContext:
  runAsNonRoot: false
  capabilities:
    drop: []
ingress:
  enabled: true
networkPolicy:
  enabled: false
"""
    res = mod.audit_helm_chart_yaml(yaml_text)
    assert res["verdict"] == "block"
    assert "image" in res["parsed_keys"]


def test_check_network_ingress() -> None:
    ok = mod.check_network_ingress({"ingress": {"enabled": True, "tls": [{"hosts": ["a.example.com"]}]}, "networkPolicy": {"enabled": True}})
    assert ok["verdict"] == "pass"


def test_handle_tool_envelope() -> None:
    out = mod.handle_tool("check_image_pins", {"images": ["registry.example.com/a:1.0.0"]})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["verdict"] == "pass"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_helm_values", {"values": "bad"})["ok"] is False
    assert mod.handle_tool("check_image_pins", {"images": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "generate_hardened_values", "--args", json.dumps({"tag": "3.0.0"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["audit"]["verdict"] == "pass"
    assert mod.main(["--tool", "audit_helm_values", "--args", "{bad"]) == 2
