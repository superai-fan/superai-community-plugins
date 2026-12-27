"""Tests for ebpf-policy-lint plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-ebpf-policy-lint"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/ebpf-policy-lint"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_audit_network_policies_flags_wildcards():
    pols = [
        {
            "name": "overbroad",
            "endpoint_selector": {},
            "egress": [
                {"to_entities": ["all"]},
                {"to_cidr": ["198.51.100.0/8"], "to_ports": [{"ports": [{"port": "*"}]}]},
            ],
        }
    ]
    res = handle_tool("audit_network_policies", {"policies": pols})
    assert res["ok"] is True
    assert res["result"]["compliant"] is False
    codes = {f["code"] for f in res["result"]["findings"]}
    assert {"EMPTY_ENDPOINT_SELECTOR", "ENTITY_ALL_WILDCARD", "WIDE_CIDR", "WILDCARD_PORT"} <= codes


def test_simulate_flow_verdict_l7():
    pols = [
        {
            "name": "api-egress",
            "endpoint_selector": {"app": "web"},
            "egress": [
                {
                    "to_endpoints": [{"app": "billing"}],
                    "to_ports": [{"ports": [{"port": "8443", "protocol": "TCP"}], "rules": {"http": [{"method": "GET", "path": "/v1/invoices"}]}}],
                }
            ],
        }
    ]
    ok = handle_tool("simulate_flow_verdict", {"policies": pols, "flow": {"direction": "egress", "source_labels": {"app": "web"}, "dest_labels": {"app": "billing"}, "port": 8443, "http_method": "GET", "http_path": "/v1/invoices"}})
    assert ok["result"]["verdict"] == "allow"

    deny = handle_tool("simulate_flow_verdict", {"policies": pols, "flow": {"direction": "egress", "source_labels": {"app": "web"}, "dest_labels": {"app": "billing"}, "port": 8443, "http_method": "DELETE", "http_path": "/v1/invoices"}})
    assert deny["result"]["verdict"] == "deny"


def test_audit_syscall_policy():
    res = handle_tool("audit_syscall_policy", {"rules": [{"name": "r1", "syscalls": ["ptrace", "bpf"], "action": "allow"}]})
    assert res["ok"] is True
    assert res["result"]["compliant"] is False

    safe = handle_tool("audit_syscall_policy", {"rules": [{"name": "r2", "syscalls": ["ptrace"], "action": "deny"}]})
    assert safe["result"]["compliant"] is True


def test_narrow_policy_from_flows():
    flows = [
        {"dest_ip": "198.51.100.20", "port": 443, "protocol": "TCP", "http_method": "GET", "http_path": "/health"},
        {"dest_entity": "kube-dns", "port": 53, "protocol": "UDP"},
    ]
    res = handle_tool("narrow_policy_from_flows", {"flows": flows, "policy_name": "tight"})
    assert res["ok"] is True
    assert res["result"]["rule_count"] == 2
    assert res["result"]["policy"]["name"] == "tight"


def test_score_policy_bundle():
    res = handle_tool("score_policy_bundle", {"policies": [], "syscall_rules": [{"name": "ok", "syscalls": ["read"], "action": "allow"}]})
    assert res["ok"] is True
    assert res["result"]["score"] == 100
    assert res["result"]["compliant"] is True


def test_simulate_flow_cidr_match():
    pols = [{"name": "db", "endpoint_selector": {"app": "api"}, "egress": [{"to_cidr": ["203.0.113.0/24"], "to_ports": [{"ports": [{"port": "5432", "protocol": "TCP"}]}]}]}]
    res = handle_tool("simulate_flow_verdict", {"policies": pols, "flow": {"direction": "egress", "source_labels": {"app": "api"}, "dest_ip": "203.0.113.9", "port": 5432}})
    assert res["result"]["verdict"] == "allow"


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_network_policies", {"policies": "bad"})["ok"] is False
    assert handle_tool("narrow_policy_from_flows", {"flows": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "audit_syscall_policy", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "audit_syscall_policy", "--args", '{"rules":[]}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["compliant"] is True
