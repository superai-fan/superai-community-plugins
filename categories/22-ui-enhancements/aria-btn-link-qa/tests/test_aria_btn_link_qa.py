import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_accessible_names,
    audit_controls_markup,
    audit_interactive_semantics,
    classify_action_element,
    handle_tool_call,
)
from src.aria_btn_link_qa import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-aria-btn-link-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_interactive_semantics",
        "audit_accessible_names",
        "audit_controls_markup",
        "classify_action_element",
    }


def test_audit_controls_clean_markup():
    ok = """
    <a href="/pricing">View pricing plans</a>
    <button type="button" aria-label="Close modal"><svg></svg></button>
    <button type="submit">Save changes</button>
    """
    res = audit_controls_markup(ok)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0
    assert res["summary"]["score"] == 100.0


def test_audit_interactive_semantics_catches_bugs():
    bad = """
    <a href="#">Fake btn</a>
    <a href="javascript:void(0)">JS link</a>
    <div onclick="openMenu()">Click me</div>
    <span role="button">Role btn no tab</span>
    <a href="/home"><button type="button">Nested</button></a>
    <button>No type</button>
    """
    res = audit_interactive_semantics(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert "anchor-hash-button-misuse" in rules
    assert "anchor-javascript-href" in rules
    assert "clickable-non-interactive" in rules
    assert "aria-control-missing-tabindex" in rules
    assert "nested-interactive" in rules
    assert "button-missing-type" in rules
    assert res["summary"]["passed"] is False


def test_audit_accessible_names():
    markup = """
    <button type="button"><svg></svg></button>
    <a href="/info">click here</a>
    <a href="/docs">Read API docs</a>
    """
    res = audit_accessible_names(markup)
    rules = {i["rule"] for i in res["issues"]}
    assert "icon-button-missing-label" in rules
    assert "link-vague-label" in rules
    assert res["summary"]["controls_checked"] == 3


def test_classify_action_element():
    nav = classify_action_element(changes_url=True)
    assert nav["recommended_element"].startswith("<a ")

    sub = classify_action_element(submits_form=True)
    assert 'type="submit"' in sub["recommended_element"]

    act = classify_action_element(opens_modal=True)
    assert 'type="button"' in act["recommended_element"]


def test_handle_tool_call_and_errors():
    out = handle_tool_call("audit_controls_markup", {"html": '<a href="/ok">Docs</a>'})
    assert out["summary"]["passed"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    with pytest.raises(ValueError, match="html must be a string"):
        audit_interactive_semantics(123)  # type: ignore[arg-type]


def test_anchor_role_button_and_button_role_link():
    res = audit_interactive_semantics('<a href="/x" role="button">A</a><button type="button" role="link">B</button>')
    rules = {i["rule"] for i in res["issues"]}
    assert "anchor-role-button" in rules
    assert "button-role-link" in rules


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "classify_action_element",
        "--args",
        json.dumps({"mutates_state": True}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert 'type="button"' in out["recommended_element"]
