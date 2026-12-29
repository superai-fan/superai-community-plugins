"""Tests for slack-block-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import slack_block_lint as mod


def _good_card() -> dict:
    return {
        "text": "Release v1.0 deployed successfully",
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": "Release v1.0 Deployed"}},
            {"type": "section", "text": {"type": "mrkdwn", "text": "All services are healthy."}},
            {"type": "image", "image_url": "https://example.com/chart.png", "alt_text": "Latency chart"},
            {
                "type": "actions",
                "elements": [
                    {"type": "button", "action_id": "view_release", "text": {"type": "plain_text", "text": "View Release"}},
                ],
            },
        ],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-slack-block-lint"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_block_message_pass() -> None:
    res = mod.validate_block_message(_good_card())
    assert res["verdict"] == "pass"
    assert res["block_count"] == 4


def test_validate_block_message_limits_and_duplicates() -> None:
    bad = {
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": "H" * 160}},
            {"type": "image", "image_url": "http" + "://example.com/a.png"},
            {
                "type": "actions",
                "elements": [
                    {"type": "button", "action_id": "dup", "text": {"type": "plain_text", "text": "OK"}},
                    {"type": "button", "action_id": "dup", "text": {"type": "plain_text", "text": "Approve"}},
                ],
            },
        ]
    }
    res = mod.validate_block_message(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"TEXT_TOO_LONG", "INSECURE_IMAGE_URL", "MISSING_ALT_TEXT", "DUPLICATE_ACTION_ID", "MISSING_FALLBACK_TEXT"} <= codes


def test_check_action_ids() -> None:
    res = mod.check_action_ids(_good_card())
    assert res["valid"] is True
    assert res["action_ids"] == ["view_release"]


def test_audit_accessibility_vague_button() -> None:
    card = {
        "text": "Notice",
        "blocks": [
            {"type": "actions", "elements": [{"type": "button", "action_id": "b1", "text": {"type": "plain_text", "text": "click here"}}]},
        ],
    }
    res = mod.audit_accessibility(card)
    assert any(i["code"] == "VAGUE_BUTTON_LABEL" for i in res["issues"])


def test_render_plain_fallback() -> None:
    res = mod.render_plain_fallback(_good_card())
    assert "Release v1.0 Deployed" in res["text"]
    assert "[Image: Latency chart]" in res["text"]


def test_estimate_card_metrics() -> None:
    m = mod.estimate_card_metrics(_good_card(), max_blocks=50)
    assert m["block_count"] == 4
    assert m["block_headroom"] == 46
    assert m["interactive_count"] == 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("validate_block_message", {"payload": {}})["result"]["valid"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "render_plain_fallback", "--args", json.dumps({"payload": _good_card()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "All services are healthy." in out["result"]["text"]
