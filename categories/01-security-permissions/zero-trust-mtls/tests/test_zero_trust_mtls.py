"""Tests for zero-trust-mtls plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-zero-trust-mtls"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/zero-trust-mtls"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_parse_spiffe_id_valid_and_invalid():
    ok = handle_tool("parse_spiffe_id", {"spiffe_id": "spiffe://example.org/ns/prod/sa/api", "allowed_trust_domains": ["example.org"]})
    assert ok["ok"] is True
    assert ok["result"]["valid"] is True
    assert ok["result"]["trust_domain"] == "example.org"

    bad = handle_tool("parse_spiffe_id", {"spiffe_id": "spiffe://BAD.ORG/ns/*/api?x=1"})
    assert bad["result"]["valid"] is False
    assert len(bad["result"]["issues"]) >= 2


def test_evaluate_peer_policy_allow_and_deny():
    peer = {
        "spiffe_ids": ["spiffe://example.org/ns/prod/sa/billing"],
        "not_before": "2026-01-01T00:00:00Z",
        "not_after": "2026-01-10T00:00:00Z",
        "eku": ["clientAuth"],
    }
    allow_pol = {"allow": ["spiffe://example.org/ns/prod/*"], "trusted_domains": ["example.org"]}
    res_ok = handle_tool("evaluate_peer_policy", {"peer": peer, "policy": allow_pol, "at_time": "2026-01-05T00:00:00Z"})
    assert res_ok["result"]["allowed"] is True

    deny_pol = dict(allow_pol, deny=["spiffe://example.org/ns/prod/sa/billing"])
    res_deny = handle_tool("evaluate_peer_policy", {"peer": peer, "policy": deny_pol, "at_time": "2026-01-05T00:00:00Z"})
    assert res_deny["result"]["allowed"] is False


def test_evaluate_peer_policy_expired():
    peer = {"spiffe_ids": ["spiffe://example.org/sa/a"], "not_before": "2026-01-01T00:00:00Z", "not_after": "2026-01-02T00:00:00Z"}
    res = handle_tool("evaluate_peer_policy", {"peer": peer, "policy": {"allow": ["spiffe://example.org/sa/a"]}, "at_time": "2026-01-05T00:00:00Z"})
    assert res["result"]["allowed"] is False


def test_audit_cert_metadata_scoring():
    res = handle_tool(
        "audit_cert_metadata",
        {
            "cert": {
                "serial": "aa11",
                "key_type": "ecdsa-p256",
                "signature_algorithm": "ecdsa-with-sha256",
                "not_before": "2026-01-01T00:00:00Z",
                "not_after": "2026-01-04T00:00:00Z",
                "spiffe_ids": ["spiffe://example.org/ns/core/sa/gw"],
                "is_ca": False,
            }
        },
    )
    assert res["ok"] is True
    assert res["result"]["compliant"] is True
    assert res["result"]["score"] == 100

    weak = handle_tool("audit_cert_metadata", {"cert": {"signature_algorithm": "sha1WithRSA", "is_ca": True}})
    assert weak["result"]["compliant"] is False
    assert weak["result"]["score"] < 50


def test_audit_rotation_overlap_ok_and_gap():
    ok = handle_tool(
        "audit_rotation_overlap",
        {
            "active": {"serial": "01", "not_before": "2026-01-01T00:00:00Z", "not_after": "2026-01-11T00:00:00Z"},
            "next": {"serial": "02", "not_before": "2026-01-09T00:00:00Z", "not_after": "2026-01-19T00:00:00Z"},
            "min_overlap_hours": 24,
        },
    )
    assert ok["result"]["status"] == "ok"
    assert ok["result"]["overlap_hours"] == 48.0

    gap = handle_tool(
        "audit_rotation_overlap",
        {
            "active": {"serial": "01", "not_before": "2026-01-01T00:00:00Z", "not_after": "2026-01-05T00:00:00Z"},
            "next": {"serial": "02", "not_before": "2026-01-06T00:00:00Z", "not_after": "2026-01-10T00:00:00Z"},
        },
    )
    assert gap["result"]["status"] == "gap"


def test_audit_mesh_matrix():
    res = handle_tool(
        "audit_mesh_matrix",
        {
            "trusted_domains": ["example.org"],
            "services": [{"spiffe_id": "spiffe://example.org/sa/web"}],
            "rules": [
                {"source": "spiffe://example.org/sa/*", "target": "spiffe://example.org/sa/web"},
                {"source": "spiffe://evil.test/sa/x", "target": "spiffe://example.org/sa/web"},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["compliant"] is False
    assert res["result"]["high_severity_count"] >= 2


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("parse_spiffe_id", {"spiffe_id": ""})["ok"] is False
    assert handle_tool("audit_rotation_overlap", {"active": {}, "next": {}})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "parse_spiffe_id", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "parse_spiffe_id", "--args", '{"spiffe_id":"spiffe://example.org/sa/ok"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
