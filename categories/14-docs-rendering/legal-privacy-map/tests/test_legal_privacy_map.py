"""Unit tests for legal-privacy-map plugin."""

from __future__ import annotations

import json

import pytest

from src.legal_privacy_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_privacy_inventory,
    handle_tool_call,
    main,
    render_privacy_notice_html,
    render_privacy_notice_markdown,
    summarize_data_flows,
)

ITEMS_OK = [
    {
        "data_type": "Email Address",
        "category": "account",
        "purpose": "Login and security alerts",
        "legal_basis": "contract",
        "retention_days": 365,
        "third_party_shared": False,
        "deletion_path": "Account Settings -> Delete",
        "encrypted": True,
        "sensitive": False,
    },
    {
        "data_type": "Audit Logs",
        "category": "security",
        "purpose": "Compliance traceability",
        "legal_basis": "legal_obligation",
        "retention_days": 1095,
        "third_party_shared": False,
        "deletion_path": "Auto-purged after legal window",
        "encrypted": True,
        "sensitive": True,
    },
]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-legal-privacy-map"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_privacy_inventory",
        "summarize_data_flows",
        "render_privacy_notice_markdown",
        "render_privacy_notice_html",
    }


def test_audit_privacy_inventory_compliant() -> None:
    res = audit_privacy_inventory(ITEMS_OK)
    assert res["compliant"] is True
    assert res["score"] == 100
    assert res["encrypted_pct"] == 100.0


def test_audit_privacy_inventory_catches_gaps() -> None:
    bad = [
        {"data_type": "Health Note", "sensitive": True, "encrypted": False, "third_party_shared": True},
        {"data_type": "Session", "purpose": "Analytics", "legal_basis": "invalid", "retention_days": 900},
    ]
    res = audit_privacy_inventory(bad)
    assert res["compliant"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "MISSING_PURPOSE" in codes
    assert "MISSING_LEGAL_BASIS" in codes
    assert "UNENCRYPTED_SENSITIVE" in codes
    assert "MISSING_RECIPIENT" in codes
    assert "EXCESSIVE_RETENTION" in codes


def test_summarize_data_flows() -> None:
    s = summarize_data_flows(ITEMS_OK)
    assert s["item_count"] == 2
    assert s["by_category"]["account"] == 1
    assert s["by_retention_tier"]["extended (>2y)"] == 1


def test_render_privacy_notice_markdown() -> None:
    out = render_privacy_notice_markdown(ITEMS_OK, app_name="DemoApp")
    assert "# Privacy Data Summary / 隐私数据说明 — DemoApp" in out["markdown"]
    assert "privacy@example.com" in out["markdown"]


def test_render_privacy_notice_html_zero_cdn_and_escaped() -> None:
    items = [dict(ITEMS_OK[0], data_type="Name <script>")]
    out = render_privacy_notice_html(items, app_name="App <v1>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "https://" not in doc
    assert "<script>" not in doc
    assert "Name &lt;script&gt;" in doc
    assert "App &lt;v1&gt;" in doc


def test_empty_items_raises() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        audit_privacy_inventory([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("summarize_data_flows", {"items": ITEMS_OK})
    assert out["encrypted_count"] == 2
