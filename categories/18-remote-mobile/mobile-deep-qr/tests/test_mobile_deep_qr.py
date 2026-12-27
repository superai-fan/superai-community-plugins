"""Unit tests for mobile-deep-qr."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_app_link_spec,
    build_association_manifests,
    build_landing_card_html,
    generate_deeplink_matrix_svg,
    handle_tool_call,
    main,
)


def test_build_landing_card_html_zero_cdn_and_escaped() -> None:
    res = build_landing_card_html(
        app_name="SuperAI <App>",
        universal_url="https://app.example.test/open",
        ios_store_url="https://ios.example.test/download",
        android_store_url="https://android.example.test/download",
        web_fallback_url="https://web.example.test/app",
        theme="dark",
    )
    assert res["plugin_id"] == PLUGIN_ID
    assert res["audit_status"] == "pass"
    assert res["button_count"] == 3
    doc = res["html"]
    assert "<script" not in doc.lower()
    assert "SuperAI &lt;App&gt;" in doc
    assert 'xmlns="http://www.w3.org/2000/svg"' in doc


def test_generate_deeplink_matrix_svg_deterministic() -> None:
    a = generate_deeplink_matrix_svg("https://app.example.test/u/42", size_px=126)
    b = generate_deeplink_matrix_svg("https://app.example.test/u/42", size_px=126)
    assert a["svg"] == b["svg"]
    assert 'width="126"' in a["svg"]


def test_audit_app_link_spec_flags_http_and_reserved_scheme() -> None:
    res = audit_app_link_spec(
        universal_url="http://app.example.test/open",
        custom_scheme="javascript",
    )
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"DLQ-002", "DLQ-003", "DLQ-005"}.issubset(codes)


def test_audit_app_link_spec_pass() -> None:
    res = audit_app_link_spec(
        universal_url="https://app.example.test/open",
        ios_store_url="https://ios.example.test/app",
        android_store_url="https://android.example.test/app",
        web_fallback_url="https://web.example.test/app",
        custom_scheme="superaiapp",
    )
    assert res["status"] == "pass"
    assert res["findings"] == []


def test_build_association_manifests_structure() -> None:
    res = build_association_manifests(
        ios_team_id="TEAM123",
        ios_bundle_id="com.example.app",
        android_package="com.example.app",
        paths=["/join/*"],
    )
    assert res["apple_app_site_association"]["applinks"]["details"][0]["appIDs"] == ["TEAM123.com.example.app"]
    assert res["assetlinks_json"][0]["target"]["package_name"] == "com.example.app"


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        generate_deeplink_matrix_svg("https://app.example.test", size_px=10)
    with pytest.raises(ValueError):
        build_landing_card_html("", "https://app.example.test")
    with pytest.raises(ValueError):
        build_association_manifests("", "a.b", "a.b")


def test_bad_custom_scheme_format() -> None:
    res = audit_app_link_spec(
        universal_url="https://app.example.test/open",
        ios_store_url="https://ios.example.test/a",
        android_store_url="https://android.example.test/a",
        web_fallback_url="https://web.example.test/a",
        custom_scheme="9bad",
    )
    assert any(f["code"] == "DLQ-006" for f in res["findings"])


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("generate_deeplink_matrix_svg", {"url": "https://app.example.test/x"})
    assert "<svg" in out["svg"]

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
