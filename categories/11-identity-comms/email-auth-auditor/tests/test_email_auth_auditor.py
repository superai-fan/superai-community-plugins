"""Tests for email-auth-auditor plugin."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import email_auth_auditor as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-email-auth-auditor"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_audit_spf_clean_record_with_rfc5737_ranges() -> None:
    rec = "v=spf1 ip4:192.0.2.0/24 ip4:198.51.100.10 include:_spf.example.test -all"
    res = mod.audit_spf(rec, domain="example.com")
    assert res["verdict"] == "pass"
    assert res["lookup_count"] == 1
    assert res["budget_remaining"] == 9
    assert res["all_policy"] == "-all"


def test_audit_spf_nested_budget_overflow_and_cycle() -> None:
    nested = {
        "a.example.test": "v=spf1 include:b.example.test include:c.example.test include:d.example.test mx a",
        "b.example.test": "v=spf1 include:e.example.test include:f.example.test include:g.example.test ptr",
    }
    rec = "v=spf1 include:a.example.test mx a exists:%{i}.example.test +all"
    res = mod.audit_spf(rec, domain="example.com", nested_lookups=nested)
    assert res["lookup_count"] > 10
    codes = {i["code"] for i in res["issues"]}
    assert "SPF_LOOKUP_EXCEEDED" in codes
    assert "DEPRECATED_PTR" in codes
    assert "SPF_PASS_ALL" in codes

    cyc = mod.audit_spf(
        "v=spf1 include:loop.example.test -all",
        domain="example.com",
        nested_lookups={"loop.example.test": "v=spf1 include:loop.example.test -all"},
    )
    assert any(i["code"] == "SPF_LOOP" for i in cyc["issues"])


def test_audit_spf_invalid_cidr_and_missing_version() -> None:
    bad_ver = mod.audit_spf("include:_spf.example.test -all")
    assert bad_ver["verdict"] == "fail"
    bad_ip = mod.audit_spf("v=spf1 ip4:203.0.113.999 -all")
    assert any(i["code"] == "INVALID_IP4" for i in bad_ip["issues"])


def test_audit_dkim_rsa_ed25519_and_revoked() -> None:
    rsa2048_b64 = base64.b64encode(bytes(range(256)) + b"\x01" * 38).decode("ascii")
    res = mod.audit_dkim(f"v=DKIM1; k=rsa; h=sha256; p={rsa2048_b64}", selector="s1", domain="example.com")
    assert res["verdict"] == "pass"
    assert res["key_info"]["estimated_bits"] == 2048

    ed_b64 = base64.b64encode(b"\x07" * 32).decode("ascii")
    ed_res = mod.audit_dkim(f"v=DKIM1; k=ed25519; p={ed_b64}")
    assert ed_res["verdict"] == "pass"
    assert ed_res["key_info"]["estimated_bits"] == 256

    rev = mod.audit_dkim("v=DKIM1; k=rsa; p=")
    assert rev["key_info"]["revoked"] is True

    weak = mod.audit_dkim(f"v=DKIM1; k=rsa; h=sha1; t=y; p={base64.b64encode(b'x' * 150).decode('ascii')}")
    codes = {i["code"] for i in weak["issues"]}
    assert "DEPRECATED_RSA_1024" in codes
    assert "WEAK_HASH_ALG" in codes
    assert "DKIM_TESTING_MODE" in codes


def test_audit_dmarc_strict_and_weak() -> None:
    strict = "v=DMARC1; p=reject; sp=reject; adkim=s; aspf=s; pct=100; rua=mailto:dmarc@example.com; fo=1:s"
    res = mod.audit_dmarc(strict, domain="example.com")
    assert res["verdict"] == "pass"
    assert res["score"] == 100
    assert res["alignment"] == {"adkim": "s", "aspf": "s"}

    weak = "v=DMARC1; p=none; pct=25; rua=https://example.com/report; fo=x"
    wres = mod.audit_dmarc(weak)
    codes = {i["code"] for i in wres["issues"]}
    assert "DMARC_MONITOR_ONLY" in codes
    assert "PARTIAL_PCT" in codes
    assert "INVALID_REPORT_URI" in codes
    assert "INVALID_FO" in codes


def test_score_domain_posture_and_hardened_records() -> None:
    rsa2048_b64 = base64.b64encode(b"\x02" * 294).decode("ascii")
    posture = mod.score_domain_posture(
        domain="example.com",
        spf_record="v=spf1 include:_spf.example.test -all",
        dkim_record=f"v=DKIM1; k=rsa; p={rsa2048_b64}",
        dmarc_record="v=DMARC1; p=reject; sp=reject; adkim=s; aspf=s; pct=100; rua=mailto:sec@example.com",
    )
    assert posture["overall_score"] >= 95
    assert posture["grade"] == "A"
    assert posture["spoofing_risk"] == "low"

    gen = mod.generate_hardened_records(
        domain="example.com",
        include_domains=["_spf.example.test"],
        ip4_ranges=["203.0.113.0/24"],
        selector="m2026",
        rua_email="rua@example.com",
        ruf_email="ruf@example.com",
    )
    assert len(gen["records"]) == 3
    assert "ip4:203.0.113.0/24" in gen["records"][0]["value"]
    assert "p=reject" in gen["records"][1]["value"]
    assert gen["records"][2]["host"] == "m2026._domainkey.example.com"


def test_handle_tool_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("audit_spf", {"record": ""})["ok"] is False
    assert mod.handle_tool("generate_hardened_records", {"domain": "not a domain"})["ok"] is False
    assert mod.handle_tool("audit_dmarc", {"record": "v=DMARC1; p=reject"})["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "audit_spf", "--args", json.dumps({"record": "v=spf1 -all"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["verdict"] == "pass"
