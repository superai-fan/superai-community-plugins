"""Unit tests for superai-modal-copy-linter."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_confirmation_dialog,
    check_button_separation,
    handle_tool_call,
    render_dialog_preview_html,
    suggest_safe_copy,
)
from src.modal_copy_linter import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-modal-copy-linter"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_confirmation_dialog",
        "suggest_safe_copy",
        "check_button_separation",
        "render_dialog_preview_html",
    ]


def test_audit_confirmation_dialog_safe() -> None:
    res = audit_confirmation_dialog(
        title="Delete workspace?",
        body="This permanently deletes all workspace data and cannot be undone.",
        confirm_label="Delete workspace",
        cancel_label="Keep workspace",
        reversible=False,
        severity="critical",
        require_type_confirm=True,
    )
    assert res["safe"] is True
    assert res["score"] == 100


def test_audit_confirmation_dialog_flags_bad_copy() -> None:
    res = audit_confirmation_dialog(
        title="Are you sure?",
        body="Proceed?",
        confirm_label="OK",
        cancel_label="Don't cancel",
        reversible=False,
        severity="critical",
        require_type_confirm=False,
    )
    rules = {f["rule"] for f in res["findings"]}
    assert res["safe"] is False
    assert {
        "vague-confirm-label",
        "generic-title",
        "missing-consequence",
        "missing-type-confirm",
        "double-negative",
    } <= rules


def test_audit_verb_mismatch_and_undo_hint() -> None:
    res = audit_confirmation_dialog(
        title="Delete item?",
        body="This will remove the item immediately.",
        confirm_label="Remove now",
        reversible=True,
    )
    rules = {f["rule"] for f in res["findings"]}
    assert {"verb-mismatch", "missing-undo-hint"} <= rules


def test_suggest_safe_copy_bilingual() -> None:
    res = suggest_safe_copy("delete", "Production DB", reversible=False)
    assert "Production DB" in res["en"]["title"]
    assert "永久" in res["zh"]["body"]
    with pytest.raises(ValueError, match="Unsupported action"):
        suggest_safe_copy("explode", "x")


def test_check_button_separation() -> None:
    good = check_button_separation("Delete key", "Keep key", "danger", "secondary", "cancel", reversible=False)
    assert good["safe"] is True

    bad = check_button_separation("Same", "Same", "primary", "primary", "confirm", reversible=False)
    rules = {f["rule"] for f in bad["findings"]}
    assert bad["safe"] is False
    assert {"identical-button-styles", "non-danger-style", "unsafe-default-focus", "identical-labels"} <= rules


def test_render_dialog_preview_html_zero_cdn_and_escaped() -> None:
    res = render_dialog_preview_html(
        title="Delete <app>?",
        body="This permanently removes <app>.",
        confirm_label="Delete <app>",
        cancel_label="Keep",
    )
    markup = res["html"]
    assert 'role="alertdialog"' in markup
    assert 'aria-modal="true"' in markup
    assert "&lt;app&gt;" in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("suggest_safe_copy", {"action": "revoke", "resource_name": "Token"})
    assert res["action"] == "revoke"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
