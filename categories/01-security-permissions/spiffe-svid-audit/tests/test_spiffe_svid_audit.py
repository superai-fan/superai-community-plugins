"""Tests for spiffe-svid-audit plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-spiffe-svid-audit"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/spiffe-svid-audit"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_score_selector_strength():
    strong = handle_tool("score_selector_strength", {"selectors": ["k8s:ns:prod", "k8s:sa:api", "k8s:container-image:img"]})["result"]
    assert strong["grade"] == "strong"

    weak = handle_tool("score_selector_strength", {"selectors": ["unix:uid:0"]})["result"]
    assert weak["grade"] == "weak"
    assert len(weak["warnings"]) == 1


def test_check_svid_ttl():
    ok = handle_tool("check_svid_ttl", {"svid_type": "x509", "ttl_sec": 3600})["result"]
    assert ok["compliant"] is True
    assert ok["renew_after_sec"] == 1800.0

    bad = handle_tool("check_svid_ttl", {"svid_type": "jwt", "ttl_sec": 7200})["result"]
    assert bad["compliant"] is False


def test_audit_registration_entries():
    ok = handle_tool(
        "audit_registration_entries",
        {
            "trust_domain": "example.org",
            "entries": [
                {
                    "id": "e1",
                    "spiffe_id": "spiffe://example.org/ns/prod/sa/api",
                    "parent_id": "spiffe://example.org/agent/node-1",
                    "selectors": ["k8s:ns:prod", "k8s:sa:api", "k8s:pod-label:app=api"],
                    "ttl_sec": 3600,
                }
            ],
        },
    )
    assert ok["result"]["compliant"] is True

    bad = handle_tool(
        "audit_registration_entries",
        {"trust_domain": "example.org", "entries": [{"id": "e2", "spiffe_id": "spiffe://other.test/a", "selectors": []}]},
    )
    assert bad["result"]["compliant"] is False


def test_audit_federation_config():
    res = handle_tool(
        "audit_federation_config",
        {"federations": [{"trust_domain": "partner.example.org", "profile": "https_spiffe", "refresh_hint_hours": 72}]},
    )
    assert res["ok"] is True
    assert res["result"]["compliant"] is False
    assert res["result"]["finding_count"] == 2


def test_detect_entry_collisions():
    entries = [
        {"spiffe_id": "spiffe://example.org/a", "selectors": ["k8s:ns:prod", "k8s:sa:x"]},
        {"spiffe_id": "spiffe://example.org/b", "selectors": ["k8s:sa:x", "k8s:ns:prod"]},
    ]
    res = handle_tool("detect_entry_collisions", {"entries": entries})
    assert res["result"]["has_collisions"] is True
    assert res["result"]["collision_count"] == 1


def test_ns_only_selector_warns():
    res = handle_tool("score_selector_strength", {"selectors": ["k8s:ns:default"]})
    assert any("Namespace-only" in w for w in res["result"]["warnings"])


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("check_svid_ttl", {"svid_type": "bad", "ttl_sec": 100})["ok"] is False
    assert handle_tool("check_svid_ttl", {"svid_type": "x509", "ttl_sec": 0})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "check_svid_ttl", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "check_svid_ttl", "--args", '{"svid_type":"jwt","ttl_sec":300}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["compliant"] is True
