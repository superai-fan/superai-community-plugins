"""Tests for Omni Bot Notifier plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import omni_bot_notifier as mod


def test_build_payload_all_channels() -> None:
    for ch in ("generic", "feishu", "dingtalk", "wecom", "bot"):
        res = mod.build_notification_payload(
            channel=ch,
            title="Release 1.0",
            markdown="Build **passed**.",
            severity="success",
            mentions=["alice"],
            timestamp=1700000000,
        )
        assert res["channel"] == ch
        assert res["severity"] == "success"
        assert res["truncated"] is False
        assert res["byte_length"] > 0
        assert isinstance(res["payload"], dict)


def test_markdown_truncation_closes_code_fence() -> None:
    long_md = "Intro line\n```python\n" + ("print('hello world')\n" * 40)
    out, truncated = mod.truncate_markdown_utf8(long_md, max_bytes=160)
    assert truncated is True
    assert len(out.encode("utf-8")) <= 160
    assert out.count("```") % 2 == 0
    assert "truncated" in out


def test_hmac_signing_deterministic() -> None:
    f_sig = mod.sign_notification("feishu", "demo-signing-token", timestamp=1700000000)
    assert f_sig["algorithm"] == "HMAC-SHA256"
    assert f_sig["payload_fields"]["timestamp"] == "1700000000"
    assert f_sig["payload_fields"]["sign"] == f_sig["signature"]

    d_sig = mod.sign_notification("dingtalk", "demo-signing-token", timestamp=1700000000)
    assert "sign" in d_sig["query_params"]
    assert d_sig["query_params"]["timestamp"] == "1700000000"

    g_sig = mod.sign_notification("generic", "demo-signing-token", payload={"a": 1}, timestamp=1700000000)
    assert g_sig["signature"].startswith("sha256=")
    assert g_sig["headers"]["X-SuperAI-Signature"] == g_sig["signature"]


def test_dispatch_dry_run_pluggable_transport() -> None:
    captured: list[dict] = []

    def fake_transport(envelope: dict) -> dict:
        captured.append(envelope)
        return {"mode": "custom", "accepted": True}

    res = mod.dispatch_dry_run(
        channel="dingtalk",
        title="Alert",
        markdown="CPU high",
        webhook_url="https://hooks.example.com/notify",
        severity="critical",
        secret="demo-key-value",
        timestamp=1700000000,
        transport=fake_transport,
    )
    assert len(captured) == 1
    assert res["transport_result"]["accepted"] is True
    assert res["envelope"]["signed"] is True
    assert res["envelope"]["target_url"].startswith("https://hooks.example.com/notify?timestamp=")


def test_handle_tool_validation_and_errors() -> None:
    bad_url = mod.handle_tool(
        "dispatch_dry_run",
        {
            "channel": "generic",
            "title": "Hi",
            "markdown": "Test",
            "webhook_url": "http://insecure.example.com/hook",
        },
    )
    assert bad_url["ok"] is False
    assert "https://" in bad_url["error"]

    bad_ch = mod.handle_tool(
        "build_notification_payload",
        {"channel": "unknown", "title": "Hi", "markdown": "Body"},
    )
    assert bad_ch["ok"] is False

    unknown = mod.handle_tool("no_such_tool", {})
    assert unknown["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-omni-bot-notifier"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "build_notification_payload",
        "--args",
        json.dumps({"channel": "wecom", "title": "Sync", "markdown": "Ready"}),
    ])
    assert rc == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["payload"]["msgtype"] == "markdown"


def test_manifest_fields() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID
    assert data["slug"] == "omni-bot-notifier"
    assert data["category"] == "身份与通信"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
