import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_combobox_aria,
    audit_menu_aria,
    audit_nav_widgets,
    generate_accessible_menu_html,
    handle_tool_call,
)
from src.aria_menu_linter import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-aria-menu-linter"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_menu_aria",
        "audit_combobox_aria",
        "audit_nav_widgets",
        "generate_accessible_menu_html",
    }


def test_audit_menu_aria_valid():
    markup = """
    <button type="button" id="mb" aria-haspopup="menu" aria-expanded="false" aria-controls="m1">Actions</button>
    <ul role="menu" id="m1" aria-labelledby="mb" hidden>
      <li role="menuitem">Edit</li>
      <li role="menuitemcheckbox" aria-checked="true">Pin</li>
    </ul>
    """
    res = audit_menu_aria(markup)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0


def test_audit_menu_aria_catches_errors():
    markup = """
    <button aria-haspopup="bogus" aria-controls="ghost">Open</button>
    <div role="menubar"></div>
    <li role="menuitem"></li>
    <li role="menuitemradio">Radio</li>
    """
    res = audit_menu_aria(markup)
    rules = {i["rule"] for i in res["issues"]}
    assert "trigger-invalid-haspopup" in rules
    assert "trigger-missing-expanded" in rules
    assert "trigger-dangling-controls" in rules
    assert "menu-empty" in rules
    assert "menubar-missing-label" in rules
    assert "menuitem-outside-menu" in rules
    assert "menuitem-missing-name" in rules
    assert "menuitem-invalid-checked" in rules
    assert res["summary"]["passed"] is False


def test_audit_combobox_aria_valid_and_broken():
    ok = """
    <label for="cb1">City</label>
    <input id="cb1" role="combobox" aria-expanded="true" aria-controls="lb1"
           aria-activedescendant="opt1" aria-autocomplete="list">
    <ul id="lb1" role="listbox"><li id="opt1" role="option">Tokyo</li></ul>
    """
    assert audit_combobox_aria(ok)["summary"]["passed"] is True

    bad = """
    <input role="combobox" aria-expanded="maybe" aria-controls="p1"
           aria-activedescendant="missing" aria-autocomplete="magic">
    <div id="p1" role="region">Not a listbox</div>
    """
    res_bad = audit_combobox_aria(bad)
    rules = {i["rule"] for i in res_bad["issues"]}
    assert "combobox-missing-label" in rules
    assert "combobox-invalid-expanded" in rules
    assert "combobox-controls-invalid-role" in rules
    assert "combobox-dangling-activedescendant" in rules
    assert "combobox-invalid-autocomplete" in rules


def test_audit_nav_widgets_duplicate_id():
    markup = """
    <button id="x" aria-haspopup="menu" aria-expanded="false" aria-controls="x">A</button>
    <ul id="x" role="menu" hidden><li role="menuitem">Go</li></ul>
    """
    res = audit_nav_widgets(markup)
    assert res["summary"]["duplicate_ids"] == 1
    assert any(i["rule"] == "duplicate-id" for i in res["issues"])


def test_generate_accessible_menu_html_roundtrip():
    gen = generate_accessible_menu_html(
        button_label="File",
        items=[
            {"label": "New"},
            {"label": "Auto-save", "role": "menuitemcheckbox", "checked": True},
        ],
        menu_id="file-menu",
    )
    assert "https://" not in gen["html"]
    audit = audit_menu_aria(gen["html"])
    assert audit["summary"]["passed"] is True
    assert audit["summary"]["warnings"] == 0


def test_handle_tool_call_and_errors():
    out = handle_tool_call("audit_nav_widgets", {"html": "<div></div>"})
    assert out["summary"]["passed"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("no_tool", {})

    with pytest.raises(ValueError, match="non-empty list"):
        generate_accessible_menu_html("File", [])


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "generate_accessible_menu_html",
        "--args",
        json.dumps({"button_label": "More", "items": [{"label": "Help"}]}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["item_count"] == 1
