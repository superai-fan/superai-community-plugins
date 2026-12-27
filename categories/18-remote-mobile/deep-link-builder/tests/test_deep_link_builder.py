"""Unit tests for deep-link-builder."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_campaign_url,
    build_utm_link,
    detect_campaign_collisions,
    handle_tool_call,
    strip_tracking_params,
)
from src.deep_link_builder import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-deep-link-builder"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_utm_link",
        "audit_campaign_url",
        "detect_campaign_collisions",
        "strip_tracking_params",
    }


def test_build_utm_link_normalizes_and_orders() -> None:
    out = build_utm_link(
        base_url="https://app.example.com/pricing?plan=pro#faq",
        utm_source="Weekly Newsletter",
        utm_medium="Email",
        utm_campaign="Summer Launch 2026",
        utm_content="Hero CTA",
    )
    assert "utm_campaign=summer-launch-2026" in out["url"]
    assert "utm_source=weekly-newsletter" in out["url"]
    assert "plan=pro" in out["url"]
    assert out["url"].endswith("#faq")
    assert out["warnings"] == []


def test_build_utm_link_warns_http_and_pii() -> None:
    out = build_utm_link(
        base_url="http://links.example.test/go",
        utm_source="app",
        utm_medium="push",
        utm_campaign="winback",
        extra_params={"user": "ada@example.test"},
    )
    assert len(out["warnings"]) == 2


def test_audit_campaign_url_clean_and_issues() -> None:
    good = "https://app.example.com/start?utm_campaign=q2&utm_medium=email&utm_source=digest"
    assert audit_campaign_url(good)["passed"] is True

    bad = "http://app.example.com/start?utm_source=Email&utm_source=Dup&user=bob@example.test"
    res = audit_campaign_url(bad)
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "DLB-001" in ids
    assert "DLB-003" in ids
    assert "DLB-004" in ids
    assert "DLB-007" in ids


def test_detect_campaign_collisions() -> None:
    specs = [
        {"id": "c1", "base_url": "https://app.example.com/a", "utm_source": "News", "utm_medium": "Email", "utm_campaign": "Launch"},
        {"id": "c2", "base_url": "https://app.example.com/a", "utm_source": "news", "utm_medium": "email", "utm_campaign": "launch"},
        {"id": "c3", "base_url": "https://app.example.com/b", "utm_source": "social", "utm_medium": "post", "utm_campaign": "launch"},
    ]
    res = detect_campaign_collisions(specs)
    assert res["clean"] is False
    assert res["url_collision_count"] == 1
    assert res["utm_collision_count"] == 1


def test_strip_tracking_params_preserves_functional() -> None:
    raw = "https://app.example.com/doc?id=42&utm_source=x&fbclid=abc&custom_ref=1#top"
    out = strip_tracking_params(raw, extra_strip_keys=["custom_ref"])
    assert out["cleaned_url"] == "https://app.example.com/doc?id=42#top"
    assert out["removed_count"] == 3


def test_build_utm_link_missing_scheme_raises() -> None:
    with pytest.raises(ValueError, match="scheme"):
        build_utm_link("/relative", "a", "b", "c")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("strip_tracking_params", {"url": "https://app.example.com/?a=1&utm_source=s"})
    assert res["cleaned_url"] == "https://app.example.com/?a=1"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
