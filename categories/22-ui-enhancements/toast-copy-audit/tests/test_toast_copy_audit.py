"""Unit tests for superai-toast-copy-audit."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_feedback_message,
    batch_audit_feedback,
    compute_reading_time,
    handle_tool_call,
    suggest_surface_upgrade,
)
from src.toast_copy_audit import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-toast-copy-audit"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_feedback_message",
        "batch_audit_feedback",
        "compute_reading_time",
        "suggest_surface_upgrade",
    ]


def test_audit_feedback_message_clean() -> None:
    res = audit_feedback_message(
        "Item archived",
        surface="toast",
        severity="info",
        duration_ms=4000,
        has_undo=True,
    )
    assert res["healthy"] is True
    assert res["score"] == 100


def test_audit_feedback_message_flags_issues() -> None:
    res = audit_feedback_message(
        "Item deleted with failed traceback error " + "x" * 70,
        surface="toast",
        severity="success",
        duration_ms=800,
        has_undo=False,
        action_label="Click here to review details",
    )
    rules = {i["rule"] for i in res["issues"]}
    assert res["healthy"] is False
    assert {
        "message-too-long",
        "duration-too-short",
        "missing-undo-action",
        "severity-tone-mismatch",
        "raw-jargon",
        "action-label-long",
    } <= rules


def test_batch_audit_feedback() -> None:
    res = batch_audit_feedback([
        {"message": "Saved", "surface": "toast", "severity": "success", "duration_ms": 3500},
        {"message": "Upload failed", "surface": "toast", "severity": "success"},
    ])
    assert res["checked_count"] == 2
    assert res["unhealthy_count"] == 1
    assert res["all_healthy"] is False


def test_compute_reading_time_en_and_cjk() -> None:
    en = compute_reading_time("Settings saved successfully", severity="success")
    assert en["recommended_ms"] >= 3000

    zh = compute_reading_time("保存失败，请检查网络后重试", severity="error")
    assert zh["cjk_chars"] > 0
    assert zh["persist_recommended"] is True
    assert zh["recommended_ms"] >= 7000


def test_suggest_surface_upgrade() -> None:
    assert suggest_surface_upgrade("Saved", severity="success")["recommended_surface"] == "toast"
    assert suggest_surface_upgrade("Delete all?", requires_decision=True)["recommended_surface"] == "modal"
    assert suggest_surface_upgrade("Payment failed " * 8, severity="error", action_count=2)["recommended_surface"] == "banner"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_feedback_message("   ")
    with pytest.raises(ValueError, match="Unsupported surface"):
        audit_feedback_message("Hi", surface="popup")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_reading_time", {"message": "Done"})
    assert res["recommended_ms"] >= 3500
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
