"""Tests for dnssec-zone-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dnssec_zone_audit as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

_SAMPLE_ZONE = """
$TTL 3600
$ORIGIN example.com.
@ IN SOA ns1.example.com. admin.example.com. ( 2026030101 7200 1800 1209600 300 )
@ IN NS ns1.example.com.
@ IN NS ns2.example.com.
@ IN A 192.0.2.10
@ IN MX 10 mail.example.com.
@ IN CAA 0 issue "example-ca.test"
www IN CNAME @
@ IN DNSKEY 257 3 13 AAAA
@ IN DS 12345 13 2 BBBB
@ IN RRSIG A 13 2 3600 20260401000000 20260201000000 12345 example.com. SIGDATA
"""


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dnssec-zone-audit"
    assert manifest["slug"] == "dnssec-zone-audit"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_parse_zonefile_multiline_and_directives() -> None:
    parsed = mod.parse_zonefile(_SAMPLE_ZONE)
    assert parsed["origin"] == "example.com."
    assert parsed["default_ttl"] == 3600
    assert parsed["parse_errors"] == []
    types = {r["type"] for r in parsed["records"]}
    assert {"SOA", "NS", "A", "MX", "CAA", "CNAME", "DNSKEY", "DS", "RRSIG"} <= types


def test_audit_healthy_zone_passes() -> None:
    parsed = mod.parse_zonefile(_SAMPLE_ZONE)
    res = mod.audit_zone_records(parsed["records"], origin="example.com.")
    assert res["verdict"] == "pass"
    assert res["health_score"] == 100


def test_audit_bad_zone_flags_apex_cname_and_missing_caa() -> None:
    bad_zone = """
$TTL 30
@ IN NS ns1.example.com.
@ IN CNAME target.example.org.
@ IN A 198.51.100.5
sub IN CNAME ghost
"""
    parsed = mod.parse_zonefile(bad_zone)
    res = mod.audit_zone_records(parsed["records"], origin="example.com.")
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"DNS-TTL-LOW", "CNAME-AT-APEX", "CNAME-COEXISTENCE", "CNAME-DANGLING-LOCAL", "ZONE-MISSING-SOA", "ZONE-LOW-NS", "ZONE-MISSING-CAA"} <= ids


def test_audit_dnssec_records_modern_vs_weak() -> None:
    ok = mod.audit_dnssec_records(
        dnskeys=[{"flags": 257, "protocol": 3, "algorithm": 13}],
        ds_records=[{"key_tag": 1234, "algorithm": 13, "digest_type": 2}],
    )
    assert ok["verdict"] == "pass"

    weak = mod.audit_dnssec_records(
        dnskeys=[{"flags": 256, "protocol": 3, "algorithm": 5}],
        ds_records=[{"key_tag": 1234, "algorithm": 5, "digest_type": 1}],
    )
    assert weak["verdict"] == "block"
    ids = {f["rule_id"] for f in weak["findings"]}
    assert {"DNSKEY-WEAK-ALG", "DNSKEY-NO-KSK", "DS-WEAK-ALG", "DS-SHA1-DIGEST"} <= ids


def test_check_rrsig_expiry() -> None:
    sigs = [
        {"type_covered": "A", "algorithm": 13, "inception": "20260201000000", "expiration": "20260401000000"},
        {"type_covered": "MX", "algorithm": 13, "inception": "20260201000000", "expiration": "20260220000000"},
        {"type_covered": "TXT", "algorithm": 13, "inception": "20260201000000", "expiration": "20260304000000"},
    ]
    res = mod.check_rrsig_expiry(sigs, as_of="2026-03-01T00:00:00Z", warn_days=7)
    assert res["verdict"] == "block"
    statuses = {d["type_covered"]: d["status"] for d in res["details"]}
    assert statuses == {"A": "valid", "MX": "expired", "TXT": "expiring_soon"}


def test_score_zone_health() -> None:
    out = mod.handle_tool("score_zone_health", {"zone_text": _SAMPLE_ZONE, "as_of": "2026-03-01T00:00:00Z"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["verdict"] == "pass"
    assert out["result"]["health_score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("check_rrsig_expiry", {"rrsigs": []})["ok"] is False
    assert mod.handle_tool("parse_zonefile", {"zone_text": 123})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "parse_zonefile", "--args", json.dumps({"zone_text": "@ IN A 203.0.113.1\n"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["record_count"] == 1
    assert mod.main(["--tool", "parse_zonefile", "--args", "{bad"]) == 2
