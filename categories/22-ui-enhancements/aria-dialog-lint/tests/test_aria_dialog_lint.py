"""Unit tests for superai-aria-dialog-lint."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_aria_components,
    audit_combobox_accordion,
    audit_dialog_pattern,
    audit_tabs_pattern,
    handle_tool_call,
)
from src.aria_dialog_lint import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-aria-dialog-lint"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_dialog_pattern",
        "audit_tabs_pattern",
        "audit_combobox_accordion",
        "audit_aria_components",
    ]


def test_audit_dialog_pattern_valid() -> None:
    markup = (
        '<div role="dialog" aria-modal="true" aria-labelledby="dlg-title">'
        '<h2 id="dlg-title">Delete Project</h2>'
        '<button type="button">Cancel</button>'
        '<button type="button">Confirm</button></div>'
    )
    res = audit_dialog_pattern(markup)
    assert res["passed"] is True
    assert res["score"] == 100


def test_audit_dialog_pattern_catches_missing_name_and_modal() -> None:
    markup = '<div role="dialog" aria-describedby="ghost"><p>Static text only</p></div>'
    res = audit_dialog_pattern(markup)
    rules = {i["rule"] for i in res["issues"]}
    assert res["passed"] is False
    assert {
        "dialog-missing-name",
        "dialog-missing-aria-modal",
        "dialog-broken-describedby",
        "dialog-missing-close",
        "dialog-no-focusable",
    } <= rules


def test_audit_tabs_pattern_valid_and_invalid() -> None:
    good = (
        '<div role="tablist">'
        '<button role="tab" aria-selected="true" aria-controls="p1" tabindex="0">Tab 1</button>'
        '<button role="tab" aria-selected="false" aria-controls="p2" tabindex="-1">Tab 2</button>'
        '</div><div role="tabpanel" id="p1">One</div><div role="tabpanel" id="p2">Two</div>'
    )
    assert audit_tabs_pattern(good)["passed"] is True

    bad = '<div role="tablist"><button role="tab" aria-controls="missing">Broken</button></div>'
    res = audit_tabs_pattern(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert {"tab-missing-aria-selected", "tab-broken-controls", "tablist-selection-count"} <= rules


def test_audit_combobox_and_accordion() -> None:
    good = (
        '<label for="cb">City</label>'
        '<input id="cb" role="combobox" aria-expanded="false" aria-controls="cities">'
        '<ul id="cities" role="listbox"></ul>'
        '<button aria-expanded="true" aria-controls="sec1">FAQ</button>'
        '<div id="sec1">Answer</div>'
    )
    assert audit_combobox_accordion(good)["passed"] is True

    bad = '<input role="combobox" aria-controls="nope"><button aria-expanded="maybe">Oops</button>'
    res = audit_combobox_accordion(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert {
        "combobox-missing-expanded",
        "combobox-invalid-controls",
        "combobox-missing-label",
        "accordion-invalid-expanded",
    } <= rules


def test_audit_aria_components_detects_duplicate_ids() -> None:
    markup = (
        '<div role="dialog" id="dup" aria-modal="true" aria-label="One"><button>Close</button></div>'
        '<div role="dialog" id="dup" aria-modal="true" aria-label="Two"><button>Close</button></div>'
    )
    res = audit_aria_components(markup)
    assert res["passed"] is False
    assert any(i["rule"] == "duplicate-id" for i in res["issues"])


def test_empty_html_error() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_dialog_pattern("   ")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_aria_components", {"html": '<dialog open aria-label="Hi"><button>Close</button></dialog>'})
    assert res["passed"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
