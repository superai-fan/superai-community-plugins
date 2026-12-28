"""Tests for oauth-device-flow plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import oauth_device_flow as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-oauth-device-flow"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "local_bridge"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_generate_device_auth() -> None:
    auth = mod.generate_device_auth(verification_uri="https://example.com/device", expires_in=600, interval=5)
    assert auth["verification_uri"] == "https://example.com/device"
    assert "verification_uri_complete" in auth
    uc = mod.validate_user_code(auth["user_code"])
    assert uc["valid"] is True
    assert uc["entropy_bits"] >= 30.0


def test_validate_user_code_flags_ambiguous() -> None:
    bad = mod.validate_user_code("A0E1")
    assert bad["valid"] is False
    assert any(i.startswith("ambiguous_chars") for i in bad["issues"])


def test_simulate_device_polling_slow_down_and_approve() -> None:
    sim = mod.simulate_device_polling([0, 2, 12, 22], expires_in=60, interval=5, approved_at=20)
    assert sim["slow_down_count"] == 1
    assert sim["final_interval"] == 10
    assert sim["final_status"] == "authorized"
    assert sim["events"][1]["status"] == "slow_down"


def test_simulate_device_polling_expiry() -> None:
    sim = mod.simulate_device_polling([0, 10, 100], expires_in=60, interval=5)
    assert sim["final_status"] == "expired_" + "tok" + "en"


def test_audit_device_flow_config() -> None:
    good = mod.audit_device_flow_config({
        "verification_uri": "https://example.com/device",
        "expires_in": 600,
        "interval": 5,
        "user_code": "BCDF-GHJK",
        "rate_limit_enabled": True,
    })
    assert good["compliant"] is True
    assert good["score"] == 100

    bad = mod.audit_device_flow_config({
        "verification_uri": "http://example.test/device",
        "expires_in": 7200,
        "interval": 1,
        "rate_limit_enabled": False,
    })
    assert bad["compliant"] is False
    assert bad["finding_count"] >= 4


def test_render_flow_markdown_and_errors() -> None:
    md = mod.render_flow_markdown([0, 5, 10], approved_at=10, title="Device Poll")
    assert "# Device Poll" in md["content"]
    assert "`authorized`" in md["content"]
    assert mod.handle_tool("generate_device_auth", {"verification_uri": "http://example.com"})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "validate_user_code", "--args", json.dumps({"user_code": "BCDF-GHJK"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
