"""Unit tests for mobile-crash-group."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    fingerprint_crash,
    group_crash_events,
    handle_tool_call,
    normalize_stacktrace,
    render_triage_digest,
)
from src.mobile_crash_group import main


ANDROID_TRACE_A = """NullPointerException: item was null
  at com.example.app.OrderVC.bind(OrderVC.kt:42)
  at com.example.app.OrderList.render(OrderList.kt:118)
  at android.view.View.draw(View.java:2100)"""

ANDROID_TRACE_B = """NullPointerException: item was null
  at com.example.app.OrderVC.bind(OrderVC.kt:45)
  at com.example.app.OrderList.render(OrderList.kt:120)
  at android.view.View.draw(View.java:2105)"""

IOS_TRACE = """EXC_BAD_ACCESS (SIGSEGV)
0 MyApp 0x0000000104a1b2c0 CheckoutModel.submit + 144
1 UIKitCore 0x000000018a001234 sendAction + 88"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mobile-crash-group"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "normalize_stacktrace",
        "fingerprint_crash",
        "group_crash_events",
        "render_triage_digest",
    }


def test_normalize_stacktrace_android_and_ios() -> None:
    and_norm = normalize_stacktrace(ANDROID_TRACE_A)
    assert and_norm["platform"] == "android"
    assert and_norm["exception_type"] == "NullPointerException"
    assert and_norm["app_frame_count"] == 2
    assert ":<L>" in and_norm["app_frames"][0]

    ios_norm = normalize_stacktrace(IOS_TRACE)
    assert ios_norm["platform"] == "ios"
    assert ios_norm["app_frame_count"] == 1
    assert "<ADDR>" in ios_norm["app_frames"][0]
    assert "+<OFF>" in ios_norm["app_frames"][0]


def test_fingerprint_crash_collapses_line_jitter() -> None:
    fa = fingerprint_crash(ANDROID_TRACE_A)
    fb = fingerprint_crash(ANDROID_TRACE_B)
    fc = fingerprint_crash(IOS_TRACE)
    assert fa["fingerprint"] == fb["fingerprint"]
    assert fa["fingerprint"] != fc["fingerprint"]


def test_group_crash_events_clusters_and_ranks() -> None:
    events = [
        {"event_id": "e1", "user_id": "u1", "app_version": "2.1.0", "fatal": True, "stacktrace": ANDROID_TRACE_A},
        {"event_id": "e2", "user_id": "u2", "app_version": "2.1.1", "fatal": True, "stacktrace": ANDROID_TRACE_B},
        {"event_id": "e3", "user_id": "u3", "app_version": "2.1.0", "fatal": False, "stacktrace": IOS_TRACE},
    ]
    grouped = group_crash_events(events)
    assert grouped["total_events"] == 3
    assert grouped["group_count"] == 2
    assert grouped["groups"][0]["event_count"] == 2
    assert grouped["groups"][0]["affected_users"] == 2
    assert grouped["groups"][0]["versions"] == ["2.1.0", "2.1.1"]


def test_render_triage_digest() -> None:
    events = [
        {"event_id": "e1", "user_id": "u1", "app_version": "2.1.0", "stacktrace": ANDROID_TRACE_A},
        {"event_id": "e2", "user_id": "u2", "app_version": "2.1.0", "stacktrace": IOS_TRACE},
    ]
    digest = render_triage_digest(events, max_groups=5)
    assert digest["shown_groups"] == 2
    assert "# Mobile Crash Triage Digest" in digest["markdown"]
    assert "NullPointerException" in digest["markdown"]


def test_js_stacktrace_normalization() -> None:
    js_trace = "TypeError: undefined is not an object\n  at renderCard (app/Card.js:12:34)\n  at node:internal/process:80:10"
    res = normalize_stacktrace(js_trace)
    assert res["platform"] == "js"
    assert res["app_frame_count"] == 1
    assert ":<L>:<C>" in res["app_frames"][0]


def test_empty_stacktrace_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        normalize_stacktrace("   ")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("fingerprint_crash", {"stacktrace": ANDROID_TRACE_A})
    assert len(res["fingerprint"]) == 16
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
