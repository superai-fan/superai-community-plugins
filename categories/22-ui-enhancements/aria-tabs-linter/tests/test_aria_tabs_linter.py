import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_disclosure_aria,
    audit_tabs_aria,
    audit_widget_markup,
    generate_accessible_tabs_html,
    handle_tool_call,
)
from src.aria_tabs_linter import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-aria-tabs-linter"
    assert len(TOOL_SPEC) == 4
    names = {t["name"] for t in TOOL_SPEC}
    assert names == {
        "audit_tabs_aria",
        "audit_disclosure_aria",
        "audit_widget_markup",
        "generate_accessible_tabs_html",
    }


def test_audit_tabs_aria_valid_markup():
    html_ok = """
    <div role="tablist" aria-label="Settings">
      <button role="tab" id="t1" aria-selected="true" aria-controls="p1" tabindex="0">General</button>
      <button role="tab" id="t2" aria-selected="false" aria-controls="p2" tabindex="-1">Security</button>
    </div>
    <div role="tabpanel" id="p1" aria-labelledby="t1">General body</div>
    <div role="tabpanel" id="p2" aria-labelledby="t2" hidden>Security body</div>
    """
    res = audit_tabs_aria(html_ok)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0
    assert res["summary"]["score"] == 100.0


def test_audit_tabs_aria_catches_errors_and_warnings():
    html_bad = """
    <div role="tablist">
      <button role="tab" id="t1" aria-selected="true" aria-controls="missing" tabindex="-1">One</button>
      <button role="tab" id="t2" aria-selected="true">Two</button>
    </div>
    <div role="tabpanel" id="p9" aria-labelledby="ghost">Panel</div>
    <button role="tab" aria-selected="maybe"></button>
    """
    res = audit_tabs_aria(html_bad)
    rules = {i["rule"] for i in res["issues"]}
    assert "tablist-missing-label" in rules
    assert "tablist-multiple-selected" in rules
    assert "tab-dangling-aria-controls" in rules
    assert "tab-missing-aria-controls" in rules
    assert "tab-roving-tabindex-active" in rules
    assert "tabpanel-dangling-labelledby" in rules
    assert "tab-outside-tablist" in rules
    assert "tab-invalid-aria-selected" in rules
    assert "tab-missing-name" in rules
    assert res["summary"]["passed"] is False


def test_audit_disclosure_aria_valid_and_broken():
    ok = """
    <h2><button type="button" id="b1" aria-expanded="false" aria-controls="d1">More info</button></h2>
    <div id="d1" role="region" aria-labelledby="b1" hidden>Hidden text</div>
    """
    res_ok = audit_disclosure_aria(ok)
    assert res_ok["summary"]["passed"] is True
    assert res_ok["summary"]["warnings"] == 0

    bad = """
    <div aria-expanded="yes" aria-controls="nope"></div>
    <button aria-expanded="true" aria-controls="d2">Open</button>
    <div id="d2" role="region" hidden>Still hidden</div>
    <button aria-expanded="false" aria-controls="d3">Closed</button>
    <div id="d3">Visible anyway</div>
    """
    res_bad = audit_disclosure_aria(bad)
    rules = {i["rule"] for i in res_bad["issues"]}
    assert "disclosure-invalid-expanded" in rules
    assert "disclosure-non-button" in rules
    assert "disclosure-missing-name" in rules
    assert "disclosure-dangling-controls" in rules
    assert "disclosure-expanded-but-hidden" in rules
    assert "disclosure-collapsed-but-visible" in rules
    assert "accordion-region-missing-label" in rules


def test_audit_widget_markup_duplicate_id():
    markup = """
    <div role="tablist" aria-label="Demo">
      <button role="tab" id="dup" aria-selected="true" aria-controls="p1" tabindex="0">A</button>
    </div>
    <div role="tabpanel" id="p1" aria-labelledby="dup">Body</div>
    <button aria-expanded="false" id="dup" aria-controls="p1" hidden>Extra</button>
    """
    res = audit_widget_markup(markup)
    assert res["summary"]["duplicate_ids"] == 1
    assert any(i["rule"] == "duplicate-id" for i in res["issues"])


def test_generate_accessible_tabs_html_roundtrip():
    gen = generate_accessible_tabs_html(
        tabs=[
            {"id": "overview", "label": "Overview", "content": "Summary text"},
            {"id": "details", "label": "Details", "content": "Deep dive"},
        ],
        group_label="Product tabs",
        active_index=1,
    )
    assert "https://" not in gen["html"]
    audit = audit_tabs_aria(gen["html"])
    assert audit["summary"]["passed"] is True
    assert audit["summary"]["warnings"] == 0
    assert audit["summary"]["tabs"] == 2


def test_handle_tool_call_and_errors():
    out = handle_tool_call("audit_widget_markup", {"html": "<div></div>"})
    assert out["summary"]["passed"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bogus", {})

    with pytest.raises(ValueError, match="non-empty list"):
        generate_accessible_tabs_html([])

    with pytest.raises(ValueError, match="html must be a string"):
        audit_tabs_aria(123)  # type: ignore[arg-type]


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "generate_accessible_tabs_html",
        "--args",
        json.dumps({"tabs": [{"id": "a", "label": "Alpha", "content": "OK"}]}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["tab_count"] == 1
