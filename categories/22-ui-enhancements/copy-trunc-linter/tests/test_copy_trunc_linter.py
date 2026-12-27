"""Unit tests for superai-copy-trunc-linter."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_label_truncation,
    estimate_text_width,
    generate_ellipsis_css,
    handle_tool_call,
    suggest_concise_rewrite,
)
from src.copy_trunc_linter import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-copy-trunc-linter"
    assert [t["name"] for t in TOOL_SPEC] == [
        "estimate_text_width",
        "audit_label_truncation",
        "suggest_concise_rewrite",
        "generate_ellipsis_css",
    ]


def test_estimate_text_width_cjk_and_bold() -> None:
    latin = estimate_text_width("iiii", font_size_px=14)
    wide = estimate_text_width("MMMM", font_size_px=14)
    cjk = estimate_text_width("保存设置", font_size_px=14)
    cjk_bold = estimate_text_width("保存设置", font_size_px=14, bold=True)
    assert wide["estimated_width_px"] > latin["estimated_width_px"]
    assert cjk["cjk_count"] == 4
    assert cjk_bold["estimated_width_px"] > cjk["estimated_width_px"]


def test_audit_label_truncation_flags_overflow() -> None:
    labels = [
        {"id": "ok", "text": "Save", "max_width_px": 100, "role": "button"},
        {"id": "bad", "text": "Please click here to update configuration", "max_width_px": 120, "role": "button"},
    ]
    res = audit_label_truncation(labels)
    assert res["all_fit"] is False
    assert res["truncated_count"] == 1
    bad_item = [i for i in res["items"] if i["id"] == "bad"][0]
    assert bad_item["truncates"] is True
    assert bad_item["recommended_title_attr"] is True
    assert bad_item["rewrite"] is not None


def test_audit_multiline_clamp() -> None:
    res = audit_label_truncation([{"id": "card", "text": "Summary " * 6, "max_width_px": 160, "max_lines": 2}])
    assert res["items"][0]["max_lines"] == 2
    assert res["items"][0]["estimated_lines"] >= 2


def test_suggest_concise_rewrite_en_and_zh() -> None:
    en = suggest_concise_rewrite("Please click here to edit configuration", max_width_px=100)
    assert en["saved_px"] > 0
    assert "config" in en["suggestion"].lower()

    zh = suggest_concise_rewrite("请点击此处保存您的设置", max_width_px=80)
    assert zh["saved_px"] > 0
    assert "请点击" not in zh["suggestion"]


def test_generate_ellipsis_css() -> None:
    single = generate_ellipsis_css("nav-item", max_lines=1)
    assert "text-overflow: ellipsis;" in single["css"]
    assert "min-width: 0;" in single["css"]

    multi = generate_ellipsis_css("card-desc", max_lines=3)
    assert "-webkit-line-clamp: 3;" in multi["css"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="positive"):
        estimate_text_width("hi", font_size_px=0)
    with pytest.raises(ValueError, match="non-empty"):
        audit_label_truncation([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("estimate_text_width", {"text": "Hello"})
    assert res["estimated_width_px"] > 0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
