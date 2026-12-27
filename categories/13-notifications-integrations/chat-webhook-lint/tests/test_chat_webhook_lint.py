"""Unit tests for chat-webhook-lint."""

from __future__ import annotations

import json

import pytest

from src.chat_webhook_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_mention_storm,
    handle_tool_call,
    lint_bot_payload,
    main,
    simulate_rate_quota,
    split_bot_message,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-chat-webhook-lint"
    assert [t["name"] for t in TOOL_SPEC] == [
        "lint_bot_payload",
        "detect_mention_storm",
        "simulate_rate_quota",
        "split_bot_message",
    ]


def test_lint_bot_payload_valid_and_violations() -> None:
    ok = lint_bot_payload(
        profile="feishu_bot",
        text="Release v2.0 deployed cleanly.",
        buttons=[{"label": "Details", "url": "https://status.example.test/r/2"}],
        fields=[{"label": "Env", "value": "prod"}],
    )
    assert ok["valid"] is True

    bad = lint_bot_payload(
        profile="feishu_bot",
        text="x" * 8100,
        buttons=[{"label": f"B{i}", "url": "javascript:x()"} for i in range(5)],
    )
    assert bad["valid"] is False
    assert any("character count" in e for e in bad["errors"])
    assert any("button count" in e for e in bad["errors"])
    assert any("unsafe scheme" in e for e in bad["errors"])


def test_detect_mention_storm_flags_and_sanitizes() -> None:
    res = detect_mention_storm("@all please check @u1 @u2 @u3 @u4 @u5 @u6", max_user_mentions=4, allow_broadcast=False)
    assert res["storm_detected"] is True
    assert res["broadcast_mention_count"] == 1
    assert res["user_mention_count"] == 6
    assert "@all" not in res["sanitized_text"].lower()
    assert "[at-all]" in res["sanitized_text"]


def test_simulate_rate_quota_throttles_rps_and_rpm() -> None:
    burst = [i * 0.1 for i in range(8)]
    res = simulate_rate_quota(burst, profile="feishu_bot")
    assert res["accepted_count"] == 5
    assert res["throttled_count"] == 3
    assert res["recommended_min_spacing_sec"] == 3.0

    rpm_burst = [i * 2.0 for i in range(25)]
    res2 = simulate_rate_quota(rpm_burst, profile="dingtalk_bot")
    assert res2["accepted_count"] == 20
    assert res2["throttled_count"] == 5


def test_split_bot_message_respects_utf8_bytes() -> None:
    text = "\n".join(f"Line {i}: 状态正常 Deploy OK" for i in range(20))
    res = split_bot_message(text, profile="generic_markdown", max_bytes=180)
    assert res["chunk_count"] >= 3
    assert res["max_chunk_bytes"] <= 180
    assert res["chunks"][0].startswith("[1/")


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unsupported profile"):
        lint_bot_payload(profile="pigeon")
    with pytest.raises(ValueError, match="max_bytes"):
        split_bot_message("hi", max_bytes=16)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("detect_mention_storm", {"text": "Normal message for @alice"})
    assert out["ok"] is True
    assert out["result"]["storm_detected"] is False

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_empty_message_split() -> None:
    res = split_bot_message("")
    assert res["chunk_count"] == 0
    assert res["chunks"] == []
