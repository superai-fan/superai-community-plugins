"""Tests for oidc-backchannel plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-oidc-backchannel"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/oidc-backchannel"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_build_and_validate_logout_token():
    stub = handle_tool("build_logout_token_stub", {"issuer": "https://idp.example.org", "client_id": "rp-1", "sid": "s1", "iat": 1000})["result"]["claims"]
    res = handle_tool("validate_logout_token", {"claims": stub, "expected_issuer": "https://idp.example.org", "expected_audience": "rp-1", "now_epoch": 1050})
    assert res["ok"] is True
    assert res["result"]["valid"] is True


def test_validate_logout_token_rejects_nonce_and_replay():
    stub = handle_tool("build_logout_token_stub", {"issuer": "https://idp.example.org", "client_id": "rp-1", "sub": "u1", "iat": 1000})["result"]["claims"]
    stub["nonce"] = "forbidden-123"
    res = handle_tool("validate_logout_token", {"claims": stub, "seen_jtis": [stub["jti"]]})
    assert res["result"]["valid"] is False
    codes = {i["code"] for i in res["result"]["issues"]}
    assert {"FORBIDDEN_NONCE", "REPLAYED_JTI"} <= codes


def test_validate_logout_token_requires_sub_or_sid():
    bad = {"iss": "https://idp.example.org", "aud": "rp-1", "iat": 1000, "jti": "j1", "events": {"https://example.org/event/backchannel-logout": {}}}
    res = handle_tool("validate_logout_token", {"claims": bad})
    assert res["result"]["valid"] is False
    assert any(i["code"] == "MISSING_SUB_AND_SID" for i in res["result"]["issues"])


def test_validate_frontchannel_uri():
    ok = handle_tool("validate_frontchannel_uri", {"uri": "https://app.example.com/logout", "session_required": True, "supports_iframe": True})
    assert ok["result"]["valid"] is True

    bad = handle_tool("validate_frontchannel_uri", {"uri": "http://app.example.com/logout?x=1#frag", "session_required": False})
    assert bad["result"]["valid"] is False
    assert len(bad["result"]["issues"]) >= 3


def test_check_discovery_logout():
    ok = handle_tool("check_discovery_logout", {"metadata": {"end_session_endpoint": "https://idp.example.org/logout", "backchannel_logout_supported": True, "backchannel_logout_session_supported": True}})
    assert ok["result"]["compliant"] is True

    bad = handle_tool("check_discovery_logout", {"metadata": {"backchannel_logout_supported": True}})
    assert bad["result"]["compliant"] is False


def test_simulate_rp_fanout():
    res = handle_tool(
        "simulate_rp_fanout",
        {
            "max_attempts": 2,
            "timeout_ms": 1000,
            "rps": [
                {"client_id": "web", "status_code": 200, "latency_ms": 100},
                {"client_id": "admin", "status_code": 500, "latency_ms": 100, "succeeds_on_attempt": 5},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["all_logged_out"] is False
    assert res["result"]["lingering_count"] == 1
    assert res["result"]["coverage_pct"] == 50.0


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("validate_logout_token", {"claims": "bad"})["ok"] is False
    assert handle_tool("simulate_rp_fanout", {"rps": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "build_logout_token_stub", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "build_logout_token_stub", "--args", '{"issuer":"https://idp.example.org","client_id":"c1","sid":"s9"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["claims"]["sid"] == "s9"
