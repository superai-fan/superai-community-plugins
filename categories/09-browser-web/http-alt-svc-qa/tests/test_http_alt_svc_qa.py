"""Tests for superai-http-alt-svc-qa."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-http-alt-svc-qa"
    assert manifest["slug"] == "http-alt-svc-qa"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_parse_hsts_header() -> None:
    resp = handle_tool("parse_hsts_header", {"hsts": "max-age=63072000; includeSubDomains; preload"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["valid"] is True
    assert res["max_age"] == 63_072_000
    assert res["include_subdomains"] is True
    assert res["preload"] is True


def test_audit_hsts_preload_pass_and_fail() -> None:
    good = handle_tool("audit_hsts_preload", {"hsts": "max-age=31536000; includeSubDomains; preload"})
    assert good["ok"] is True
    assert good["result"]["preload_eligible"] is True
    assert good["result"]["score"] == 100

    bad = handle_tool("audit_hsts_preload", {"hsts": "max-age=3600", "is_https": False})
    assert bad["ok"] is True
    assert bad["result"]["preload_eligible"] is False
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert "hsts_over_plain_http" in codes
    assert "hsts_max_age_below_preload" in codes
    assert "missing_include_subdomains" in codes
    assert "missing_preload_directive" in codes


def test_parse_alt_svc_header() -> None:
    resp = handle_tool("parse_alt_svc_header", {"alt_svc": 'h3=":443"; ma=86400; persist=1, h2="alt.example.com:8443"; ma=3600'})
    assert resp["ok"] is True
    res = resp["result"]
    assert len(res["entries"]) == 2
    assert res["entries"][0]["protocol"] == "h3"
    assert res["entries"][0]["port"] == 443
    assert res["entries"][0]["persist"] == 1
    assert res["entries"][1]["host"] == "alt.example.com"


def test_audit_alt_svc_header_flags_issues() -> None:
    resp = handle_tool("audit_alt_svc_header", {"alt_svc": 'h3-29=":443"; ma=9999999, h2c=":99999"'})
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "deprecated_http3_draft_alpn" in codes
    assert "excessive_alt_svc_ma" in codes
    assert "cleartext_alt_svc" in codes
    assert "invalid_alt_svc_port" in codes


def test_alt_svc_clear_directive() -> None:
    resp = handle_tool("parse_alt_svc_header", {"alt_svc": "clear"})
    assert resp["ok"] is True
    assert resp["result"]["is_clear"] is True


def test_transport_headers_summary() -> None:
    resp = handle_tool(
        "transport_headers_summary",
        {
            "hsts": "max-age=63072000; includeSubDomains; preload",
            "alt_svc": 'h3=":443"; ma=86400',
            "expect_ct": "max-age=86400",
        },
    )
    assert resp["ok"] is True
    assert resp["result"]["overall_score"] == 95
    assert len(resp["result"]["warnings"]) == 1


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("parse_hsts_header", {"hsts": 123})["ok"] is False
    assert handle_tool("parse_alt_svc_header", {"alt_svc": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_hsts_preload", "--args", json.dumps({"hsts": "max-age=31536000; includeSubDomains; preload"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "audit_hsts_preload", "--args", "{bad"]) == 1
