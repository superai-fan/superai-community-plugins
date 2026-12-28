"""Tests for network-policy-k8s plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import network_policy_k8s as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-network-policy-k8s"
    assert manifest["slug"] == "network-policy-k8s"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_generate_default_deny_passes_audit() -> None:
    dd = mod.generate_default_deny("prod")["policy"]
    aud = mod.audit_network_policies([dd])
    assert aud["verdict"] == "pass"
    assert aud["security_score"] == 100


def test_audit_flags_missing_default_deny_and_allow_all() -> None:
    bad = [{
        "metadata": {"name": "open", "namespace": "dev"},
        "spec": {"podSelector": {}, "ingress": [{}]},
    }]
    res = mod.audit_network_policies(bad)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"NP-ALLOW-ALL-RULE", "NP-NO-DEFAULT-DENY-INGRESS", "NP-NO-DEFAULT-DENY-EGRESS"} <= ids


def test_simulate_pod_traffic_allow_and_deny() -> None:
    dd = mod.generate_default_deny("prod")["policy"]
    allow_api = mod.suggest_least_privilege_policy(
        name="allow-web-to-api",
        namespace="prod",
        dest_labels={"app": "api"},
        source_labels={"app": "web"},
        port=8080,
    )["policy"]
    allow_egress = {
        "metadata": {"name": "web-egress", "namespace": "prod"},
        "spec": {
            "podSelector": {"matchLabels": {"app": "web"}},
            "policyTypes": ["Egress"],
            "egress": [{"to": [{"podSelector": {"matchLabels": {"app": "api"}}}], "ports": [{"protocol": "TCP", "port": 8080}]}],
        },
    }
    web = {"namespace": "prod", "labels": {"app": "web"}}
    api = {"namespace": "prod", "labels": {"app": "api"}}
    other = {"namespace": "prod", "labels": {"app": "other"}}

    ok = mod.simulate_pod_traffic([dd, allow_api, allow_egress], web, api, 8080)
    assert ok["allowed"] is True

    blk_src = mod.simulate_pod_traffic([dd, allow_api, allow_egress], other, api, 8080)
    assert blk_src["allowed"] is False

    blk_port = mod.simulate_pod_traffic([dd, allow_api, allow_egress], web, api, 9090)
    assert blk_port["allowed"] is False


def test_check_dns_egress() -> None:
    dd = mod.generate_default_deny("prod")["policy"]
    pod = {"name": "api-1", "namespace": "prod", "labels": {"app": "api"}}
    blocked = mod.check_dns_egress([dd], [pod])
    assert blocked["verdict"] == "fail"
    assert blocked["dns_blocked_pods"] == ["api-1"]

    allow_dns = {
        "metadata": {"name": "allow-dns", "namespace": "prod"},
        "spec": {
            "podSelector": {},
            "policyTypes": ["Egress"],
            "egress": [{"ports": [{"protocol": "UDP", "port": 53}, {"protocol": "TCP", "port": 53}]}],
        },
    }
    ok = mod.check_dns_egress([dd, allow_dns], [pod])
    assert ok["verdict"] == "pass"


def test_default_allow_without_selecting_policy() -> None:
    src = {"namespace": "open-ns", "labels": {"app": "a"}}
    dst = {"namespace": "open-ns", "labels": {"app": "b"}}
    res = mod.simulate_pod_traffic([], src, dst, 443)
    assert res["allowed"] is True


def test_handle_tool_envelope() -> None:
    out = mod.handle_tool("generate_default_deny", {"namespace": "staging"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["namespace"] == "staging"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("generate_default_deny", {"namespace": ""})["ok"] is False
    assert mod.handle_tool("audit_network_policies", {"policies": "bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "generate_default_deny", "--args", json.dumps({"namespace": "app"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["namespace"] == "app"
    assert mod.main(["--tool", "audit_network_policies", "--args", "{bad"]) == 2
