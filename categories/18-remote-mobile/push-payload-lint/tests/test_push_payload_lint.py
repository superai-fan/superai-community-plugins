"""Unit tests for push-payload-lint."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_localization_parity,
    compare_platform_limits,
    handle_tool_call,
    lint_push_payload,
    preview_lockscreen_truncation,
)
from src.push_payload_lint import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-push-payload-lint"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "lint_push_payload",
        "check_localization_parity",
        "preview_lockscreen_truncation",
        "compare_platform_limits",
    }


def test_lint_apns_happy_path() -> None:
    payload = {
        "aps": {
            "alert": {"title": "Build Green", "body": "Release 2.1 passed checks."},
            "badge": 3,
            "sound": "default",
        }
    }
    res = lint_push_payload("apns", payload, headers={"apns-collapse-id": "build-2-1"})
    assert res["passed"] is True
    assert res["payload_bytes"] < res["limit_bytes"]
    assert res["counts"]["HIGH"] == 0


def test_lint_apns_oversize_badge_silent_priority_and_pii() -> None:
    payload = {
        "aps": {"alert": {"title": "X", "body": "Y" * 4200}, "badge": -1, "content-available": 1},
        "custom": {"password": "demo-placeholder-value"},
    }
    res = lint_push_payload("apns", payload, headers={"apns-priority": "10"})
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "PPL-SIZ-001" in ids
    assert "PPL-APN-002" in ids
    assert "PPL-APN-004" in ids
    assert "PPL-SEC-001" in ids


def test_lint_fcm_ttl_channel_and_non_string_data() -> None:
    payload = {
        "notification": {"title": "Notice", "body": "Sync done"},
        "data": {"count": 42},
        "time_to_live": 99999999,
    }
    res = lint_push_payload("fcm", payload)
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "PPL-TTL-003" in ids
    assert "PPL-FCM-001" in ids
    assert "PPL-FCM-003" in ids


def test_check_localization_parity_pass_and_mismatch() -> None:
    payload = {
        "aps": {
            "alert": {
                "loc-key": "DEPLOY_MSG",
                "loc-args": ["node-a.example.test", "v3"],
            }
        }
    }
    good_catalog = {
        "en": {"DEPLOY_MSG": "Deployed %@ (%@)"},
        "zh": {"DEPLOY_MSG": "已在 %@ 部署 %@"},
    }
    assert check_localization_parity(payload, good_catalog)["passed"] is True

    bad_catalog = {
        "en": {"DEPLOY_MSG": "Deployed %@ (%@)"},
        "zh": {"DEPLOY_MSG": "已部署 %@"},
    }
    bad = check_localization_parity(payload, bad_catalog)
    assert bad["passed"] is False
    assert any(f["rule_id"] == "PPL-LOC-003" for f in bad["findings"])


def test_preview_lockscreen_truncation_from_payload() -> None:
    payload = {
        "aps": {
            "alert": {
                "title": "A very long notification title for compact mobile lock screens",
                "body": "Body text " * 25,
            }
        }
    }
    prev = preview_lockscreen_truncation(payload=payload)
    assert prev["any_truncated"] is True
    assert prev["previews"]["ios_compact"]["title_truncated"] is True
    assert prev["previews"]["android_compact"]["body_truncated"] is True
    assert prev["previews"]["ios_compact"]["title"].endswith("…")


def test_compare_platform_limits_and_webpush_http_icon() -> None:
    cmp_res = compare_platform_limits({"title": "Hi", "body": "Ready"})
    assert cmp_res["fits_all"] is True
    assert set(cmp_res["platforms"].keys()) == {"apns", "apns_voip", "fcm", "webpush"}

    web_bad = lint_push_payload("webpush", {"title": "Hi", "body": "Test", "icon": "http://app.example.com/i.png"})
    assert web_bad["passed"] is False
    assert any(f["rule_id"] == "PPL-WEB-002" for f in web_bad["findings"])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compare_platform_limits", {"payload": {"title": "ok"}})
    assert res["fits_all"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
    assert len(out["tools"]) == 4
