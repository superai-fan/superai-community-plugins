"""Tests for cookie-samesite-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cookie_samesite_lab as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-cookie-samesite-lab"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_set_cookie_attributes() -> None:
    hdr = "Set-Cookie: __Host-sid=demo123; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=3600; Priority=High"
    res = mod.parse_set_cookie(hdr)
    assert res["count"] == 1
    c = res["cookies"][0]
    assert c["name"] == "__Host-sid"
    assert c["prefix"] == "__Host-"
    assert c["persistent"] is True
    assert c["attributes"]["secure"] is True
    assert c["attributes"]["http_only"] is True
    assert c["attributes"]["same_site"] == "Strict"
    assert c["attributes"]["priority"] == "High"


def test_audit_cookies_strong_vs_weak_and_prefixes() -> None:
    strong = "__Host-auth=abc; Secure; HttpOnly; SameSite=Strict; Path=/"
    ok = mod.audit_cookies([strong], request_url="https://example.com/login")
    assert ok["score"] == 100
    assert ok["grade"] == "A"

    weak = [
        "__Host-bad=1; Domain=example.com; Path=/app; SameSite=None; Max-Age=99999999",
        "__Secure-x=2",
        "dup=a; Secure; HttpOnly; SameSite=Lax; Path=/",
        "dup=b; Secure; HttpOnly; SameSite=Lax; Path=/",
    ]
    bad = mod.audit_cookies(weak, request_url="https://example.com/app")
    codes = {f["code"] for f in bad["findings"]}
    assert {
        "host_prefix_missing_secure",
        "host_prefix_has_domain",
        "host_prefix_bad_path",
        "samesite_none_insecure",
        "max_age_exceeds_cap",
        "secure_prefix_missing_secure",
        "duplicate_cookie_name",
    }.issubset(codes)
    assert bad["score"] < 40


def test_explain_samesite_matrix() -> None:
    strict_cookie = "a=1; Secure; HttpOnly; SameSite=Strict; Path=/"
    lax_cookie = "b=2; Secure; HttpOnly; SameSite=Lax; Path=/"
    none_cookie = "c=3; Secure; SameSite=None; Path=/"

    r1 = mod.explain_samesite(strict_cookie, "https://example.com/", "https://example.com/api", "https://other.example.org/", "GET", "navigate")
    assert r1["would_send"] is False
    assert r1["reason"] == "blocked_by_samesite_strict"

    r2 = mod.explain_samesite(lax_cookie, "https://example.com/", "https://example.com/home", "https://other.example.org/", "GET", "navigate")
    assert r2["would_send"] is True
    assert r2["reason"] == "allowed_by_samesite_lax_top_level_safe"

    r3 = mod.explain_samesite(lax_cookie, "https://example.com/", "https://example.com/api", "https://other.example.org/", "POST", "fetch")
    assert r3["would_send"] is False

    r4 = mod.explain_samesite(none_cookie, "https://example.com/", "https://example.com/api", "https://other.example.org/", "POST", "fetch")
    assert r4["would_send"] is True


def test_simulate_cookie_jar_storage_and_replay() -> None:
    res = mod.simulate_cookie_jar(
        responses=[
            {
                "url": "https://app.example.com/login",
                "set_cookies": [
                    "sid=demo; Secure; HttpOnly; SameSite=Lax; Path=/",
                    "csrf=tok; Secure; SameSite=Strict; Domain=example.com; Path=/",
                    "bad=1; SameSite=None; Path=/",
                ],
            }
        ],
        requests=[
            {"url": "https://app.example.com/dashboard", "initiator_url": "https://app.example.com/", "method": "GET", "request_type": "fetch"},
            {"url": "https://app.example.com/dashboard", "initiator_url": "https://other.example.org/", "method": "GET", "request_type": "navigate"},
            {"url": "https://api.example.com/v1", "initiator_url": "https://app.example.com/", "method": "POST", "request_type": "fetch"},
        ],
    )
    assert res["stored_count"] == 2
    assert res["rejected_count"] == 1
    assert "sid=demo" in res["requests"][0]["cookie_header"]
    assert "csrf=tok" in res["requests"][0]["cookie_header"]
    assert res["requests"][1]["cookie_header"] == "sid=demo"
    # api.example.com gets csrf (domain=example.com) but not host-only sid
    assert res["requests"][2]["cookie_header"] == "csrf=tok"


def test_simulate_cookie_jar_expiry_removal() -> None:
    res = mod.simulate_cookie_jar(
        responses=[
            {"url": "https://example.com/", "set_cookies": ["tmp=1; Secure; Path=/; Max-Age=60"]},
            {"url": "https://example.com/", "set_cookies": ["tmp=0; Secure; Path=/; Max-Age=0"]},
        ],
        requests=[{"url": "https://example.com/"}],
    )
    assert res["stored_count"] == 0
    assert res["requests"][0]["cookie_header"] == ""


def test_harden_set_cookie_upgrades_score() -> None:
    out = mod.harden_set_cookie(
        ["auth=demo; Domain=example.com; Max-Age=99999999"],
        samesite="Strict",
        use_host_prefix=True,
    )
    assert out["before_score"] < 75
    assert out["after_score"] == 100
    assert out["after_grade"] == "A"
    hdr = out["hardened_headers"][0]
    assert hdr.startswith("__Host-auth=demo")
    assert "Domain=" not in hdr
    assert "Secure" in hdr and "HttpOnly" in hdr and "SameSite=Strict" in hdr


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_set_cookie", {"headers": "invalid_no_equals"})["ok"] is False
    assert mod.handle_tool("harden_set_cookie", {"headers": ["a=1"], "samesite": "Bad"})["ok"] is False
    assert mod.handle_tool("simulate_cookie_jar", {"responses": "bad", "requests": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"headers": ["__Host-sid=demo; Secure; HttpOnly; SameSite=Lax; Path=/"]})
    assert mod.main(["--tool", "audit_cookies", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grade"] == "A"
