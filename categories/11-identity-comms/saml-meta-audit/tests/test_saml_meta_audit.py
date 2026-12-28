"""Tests for saml-meta-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import saml_meta_audit as mod

IDP_XML = """
<EntityDescriptor entityID="https://idp.example.test" validUntil="2027-06-01T00:00:00Z">
  <IDPSSODescriptor WantAuthnRequestsSigned="true">
    <KeyDescriptor use="signing"><KeyInfo><X509Data><X509Certificate>DEMO-CERT-PLACEHOLDER</X509Certificate></X509Data></KeyInfo></KeyDescriptor>
    <NameIDFormat>urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress</NameIDFormat>
    <SingleLogoutService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect" Location="https://idp.example.test/slo"/>
    <SingleSignOnService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST" Location="https://idp.example.test/sso"/>
  </IDPSSODescriptor>
</EntityDescriptor>
"""

SP_XML = """
<EntityDescriptor entityID="https://sp.example.test" validUntil="2027-06-01T00:00:00Z">
  <SPSSODescriptor AuthnRequestsSigned="true" WantAssertionsSigned="true">
    <KeyDescriptor use="signing"><KeyInfo><X509Data><X509Certificate>DEMO-SP-CERT-PLACEHOLDER</X509Certificate></X509Data></KeyInfo></KeyDescriptor>
    <NameIDFormat>urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress</NameIDFormat>
    <SingleLogoutService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect" Location="https://sp.example.test/slo"/>
    <AssertionConsumerService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST" Location="https://sp.example.test/acs" index="0" isDefault="true"/>
  </SPSSODescriptor>
</EntityDescriptor>
"""


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-saml-meta-audit"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_saml_metadata_idp_and_sp() -> None:
    idp = mod.parse_saml_metadata(IDP_XML)
    assert idp["role"] == "idp"
    assert idp["flags"]["WantAuthnRequestsSigned"] is True
    assert len(idp["endpoints"]) == 2

    sp = mod.parse_saml_metadata(SP_XML)
    assert sp["role"] == "sp"
    assert sp["flags"]["WantAssertionsSigned"] is True


def test_audit_saml_security_clean_and_weak() -> None:
    good = mod.audit_saml_security(SP_XML, now_iso="2026-12-26T10:00:00Z")
    assert good["verdict"] == "pass"
    assert good["score"] == 100

    weak_xml = (
        '<EntityDescriptor entityID="https://sp.example.test" validUntil="2025-01-01T00:00:00Z">'
        '<SPSSODescriptor WantAssertionsSigned="false">'
        '<AssertionConsumerService Binding="HTTP-POST" Location="http://sp.example.test/acs"/>'
        '</SPSSODescriptor></EntityDescriptor>'
    )
    weak = mod.audit_saml_security(weak_xml, now_iso="2026-12-26T10:00:00Z", cert_expiries={"main": "2026-01-01T00:00:00Z"})
    assert weak["verdict"] == "fail"
    codes = {i["code"] for i in weak["issues"]}
    assert {"METADATA_EXPIRED", "INSECURE_BINDING_URL", "UNSIGNED_ASSERTIONS_ALLOWED", "MISSING_SIGNING_CERT", "CERT_EXPIRED"} <= codes


def test_check_idp_sp_compatibility() -> None:
    ok = mod.check_idp_sp_compatibility(IDP_XML, SP_XML)
    assert ok["compatible"] is True
    assert len(ok["common_name_id_formats"]) == 1

    unsigned_sp = SP_XML.replace('AuthnRequestsSigned="true"', 'AuthnRequestsSigned="false"')
    bad = mod.check_idp_sp_compatibility(IDP_XML, unsigned_sp)
    assert bad["compatible"] is False


def test_extract_binding_endpoints() -> None:
    res = mod.extract_binding_endpoints(SP_XML)
    assert res["endpoint_count"] == 2
    assert res["insecure_count"] == 0


def test_generate_saml_checklist() -> None:
    res = mod.generate_saml_checklist(IDP_XML, now_iso="2026-12-26T10:00:00Z")
    assert res["verdict"] == "pass"
    assert "All baseline SAML 2.0 metadata security checks passed" in res["markdown"]


def test_rejects_dtd_and_bad_root() -> None:
    assert mod.handle_tool("parse_saml_metadata", {"xml_content": "<!DOCTYPE EntityDescriptor><EntityDescriptor/>"})["ok"] is False
    assert mod.handle_tool("parse_saml_metadata", {"xml_content": "<Other/>"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "parse_saml_metadata", "--args", json.dumps({"xml_content": SP_XML})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["role"] == "sp"
