"""Unit tests for notif-template-qa."""

from __future__ import annotations

import json

import pytest

from src.notif_template_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_bilingual_template,
    audit_template_catalog,
    check_channel_length_budget,
    handle_tool_call,
    main,
    render_safe_template,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-notif-template-qa"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_bilingual_template",
        "render_safe_template",
        "check_channel_length_budget",
        "audit_template_catalog",
    ]


def test_audit_bilingual_template_valid_pair() -> None:
    res = audit_bilingual_template(
        template_id="deploy_ok",
        en="Deployed {service} v{version}",
        zh="已发布 {service} v{version}",
        channel="push",
        defaults={"service": "core", "version": "1.0.0"},
    )
    assert res["valid"] is True
    assert res["warning_count"] == 0


def test_audit_catches_slot_mismatch_and_unsafe_html() -> None:
    res = audit_bilingual_template(
        en="Alert for {service} by {owner} <script>x()</script>",
        zh="告警：{service}",
        channel="push",
    )
    assert res["valid"] is False
    assert any("missing in ZH" in e for e in res["errors"])
    assert any("unsafe HTML" in e for e in res["errors"])


def test_render_safe_template_escapes_and_uses_defaults() -> None:
    res = render_safe_template(
        "Hello {{name}} on {env} ({missing})",
        values={"name": "<Alice>"},
        defaults={"env": "prod"},
        escape_html=True,
    )
    assert "&lt;Alice&gt;" in res["rendered"]
    assert "on prod" in res["rendered"]
    assert res["defaults_used"] == ["env"]
    assert res["unresolved_slots"] == ["missing"]
    assert res["ok"] is False


def test_check_channel_length_budget_detects_overflow() -> None:
    res = check_channel_length_budget(
        en="Incident {title}",
        zh="故障 {title}",
        max_slot_values={"title": "X" * 80},
        channel="email_subject",
    )
    assert res["passed"] is False
    assert res["en_overflow"] > 0
    assert res["zh_overflow"] > 0


def test_audit_template_catalog_summary() -> None:
    cat = audit_template_catalog(
        [
            {"template_id": "t1", "en": "Hi {user}", "zh": "你好 {user}", "defaults": {"user": "friend"}},
            {"template_id": "t2", "en": "Hi {user}", "zh": "你好"},
        ]
    )
    assert cat["total_templates"] == 2
    assert cat["passed_count"] == 1
    assert cat["failed_count"] == 1
    assert cat["all_valid"] is False


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unsupported channel"):
        audit_bilingual_template("hi", "你好", channel="pigeon")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("render_safe_template", {"template": "OK {name}", "values": {"name": "bob"}})
    assert out["ok"] is True
    assert out["result"]["rendered"] == "OK bob"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
