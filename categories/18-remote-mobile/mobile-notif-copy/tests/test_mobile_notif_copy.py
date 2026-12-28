"""Unit tests for mobile-notif-copy."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_push_copy,
    handle_tool_call,
    measure_display_width,
    preview_surface_widths,
    render_notif_preview_html,
)
from src.mobile_notif_copy import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mobile-notif-copy"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_push_copy",
        "preview_surface_widths",
        "measure_display_width",
        "render_notif_preview_html",
    }


def test_measure_display_width_cjk_and_latin() -> None:
    en = measure_display_width("Hi!")
    assert en["display_units"] == 3
    zh = measure_display_width("你好世界")
    assert zh["display_units"] == 8
    assert zh["wide_char_count"] == 4


def test_preview_surface_widths_truncates_cjk() -> None:
    title = "您的远程部署任务已经顺利完成并准备切换流量"
    body = "节点已经完成健康检查，请确认发布。"
    prev = preview_surface_widths(title, body)
    assert prev["surfaces"]["ios_lock_compact"]["title_truncated"] is True
    assert prev["surfaces"]["ios_lock_compact"]["title"].endswith("…")


def test_audit_push_copy_clean_pass() -> None:
    res = audit_push_copy(
        title="Order shipped",
        body="Arrives tomorrow before noon.",
        cta_label="Track package",
    )
    assert res["passed"] is True
    assert res["score"] == 100


def test_audit_push_copy_spam_and_vague_cta() -> None:
    res = audit_push_copy(
        title="URGENT FLASH ALERT!!!",
        body="Tap now before it expires!",
        cta_buttons=["OK", "Here", "Open", "More"],
    )
    ids = {f["rule_id"] for f in res["findings"]}
    assert "MNC-005" in ids
    assert "MNC-006" in ids
    assert "MNC-007" in ids
    assert "MNC-008" in ids


def test_audit_push_copy_empty_fails() -> None:
    res = audit_push_copy("", "")
    assert res["passed"] is False
    assert res["high_count"] == 2


def test_render_notif_preview_html_escapes() -> None:
    card = render_notif_preview_html("Alert <script>", "Check node-a.example.test", cta_buttons=["Approve"])
    assert card["zero_cdn"] is True
    assert "<script>" not in card["html"]
    assert "&lt;script&gt;" in card["html"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("measure_display_width", {"text": "abc"})
    assert res["display_units"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
