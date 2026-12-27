"""Tests for lan-qr-remote-ui."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import lan_qr_remote_ui as mod  # noqa: E402


def test_manifest_fields() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-lan-qr-remote-ui"
    assert manifest["slug"] == "lan-qr-remote-ui"
    assert manifest["category"] == "远程与移动端"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_generate_qr_svg_structure() -> None:
    res = mod.handle_tool("generate_pairing_qr", {"payload": "https://host.example.test/pair?c=1", "scale": 4})
    assert res["ok"] is True
    data = res["result"]
    assert data["svg"].startswith("<svg ")
    assert data["svg"].endswith("</svg>")
    assert data["version"] >= 2
    assert data["modules"] == 17 + 4 * data["version"]
    assert "<script" not in data["svg"].lower()


def test_qr_payload_too_long_error() -> None:
    res = mod.handle_tool("generate_pairing_qr", {"payload": "x" * 200})
    assert res["ok"] is False
    assert "too long" in res["error"].lower()


def test_issue_and_validate_token_lifecycle() -> None:
    issued = mod.handle_tool(
        "issue_pairing_token",
        {
            "secret": "test-signing-key-123",
            "endpoint": "https://host.example.test/pair",
            "ttl_seconds": 120,
            "device_id": "phone-a",
            "now_ts": 1000,
        },
    )
    assert issued["ok"] is True
    token = issued["result"]["token"]

    ok_check = mod.handle_tool(
        "validate_pairing_token",
        {"token": token, "secret": "test-signing-key-123", "now_ts": 1050, "expected_device_id": "phone-a"},
    )
    assert ok_check["result"]["valid"] is True
    assert ok_check["result"]["remaining_seconds"] == 70

    expired = mod.handle_tool(
        "validate_pairing_token",
        {"token": token, "secret": "test-signing-key-123", "now_ts": 1200},
    )
    assert expired["result"]["valid"] is False
    assert expired["result"]["reason"] == "expired"


def test_validate_token_rejects_bad_sig_and_device() -> None:
    token = mod.issue_pairing_token(
        secret="secret-alpha-1",
        endpoint="https://host.example.test/p",
        device_id="dev-1",
        now_ts=500,
    )["token"]
    bad_sig = mod.validate_pairing_token(token, "wrong-secret-2", now_ts=510)
    assert bad_sig["valid"] is False
    assert bad_sig["reason"] == "invalid_signature"

    bad_dev = mod.validate_pairing_token(token, "secret-alpha-1", now_ts=510, expected_device_id="dev-2")
    assert bad_dev["valid"] is False
    assert bad_dev["reason"] == "device_mismatch"


def test_render_remote_dashboard_escapes_and_self_contained() -> None:
    res = mod.handle_tool(
        "render_remote_dashboard",
        {
            "title": "Node <Panel>",
            "services": [
                {"name": "Gateway", "status": "online", "detail": "ready"},
                {"name": "Worker", "status": "degraded", "detail": "high queue"},
            ],
            "pairing_payload": "https://host.example.test/join?k=abc",
            "expires_in_seconds": 180,
        },
    )
    assert res["ok"] is True
    page = res["result"]["html"]
    assert "Node &lt;Panel&gt;" in page
    assert "<svg " in page
    assert "<script" not in page.lower()
    assert "<link" not in page.lower()
    assert "<iframe" not in page.lower()
    assert res["result"]["healthy_count"] == 1


def test_cli_main(capsys) -> None:
    rc_list = mod.main(["--list-tools"])
    assert rc_list == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID

    rc_bad = mod.main(["--tool", "nonexistent_tool", "--args", "{}"])
    assert rc_bad == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False
