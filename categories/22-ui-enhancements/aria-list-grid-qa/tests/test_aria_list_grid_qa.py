import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_collection_widgets,
    audit_grid_aria,
    audit_list_and_feed_aria,
    audit_tree_aria,
    handle_tool_call,
)
from src.aria_list_grid_qa import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-aria-list-grid-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_list_and_feed_aria",
        "audit_tree_aria",
        "audit_grid_aria",
        "audit_collection_widgets",
    }


def test_audit_list_and_feed_clean():
    markup = """
    <ul><li>One</li><li>Two</li></ul>
    <section role="feed" aria-label="Updates">
      <article aria-posinset="1" aria-setsize="2">First</article>
      <article aria-posinset="2" aria-setsize="2">Second</article>
    </section>
    """
    res = audit_list_and_feed_aria(markup)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0


def test_audit_list_and_feed_errors():
    bad = """
    <ul><div>Not an li</div></ul>
    <div role="listitem">Orphan</div>
    <div role="feed">
      <article aria-posinset="5" aria-setsize="2">Out of range</article>
    </div>
    """
    res = audit_list_and_feed_aria(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert "list-invalid-direct-child" in rules
    assert "listitem-outside-list" in rules
    assert "feed-missing-label" in rules
    assert "feed-posinset-out-of-range" in rules


def test_audit_tree_aria_valid_and_broken():
    ok = """
    <ul role="tree" aria-label="Files">
      <li role="treeitem" aria-expanded="true" aria-level="1">src
        <ul role="group"><li role="treeitem" aria-level="2">app.py</li></ul>
      </li>
    </ul>
    """
    assert audit_tree_aria(ok)["summary"]["passed"] is True

    bad = """
    <ul role="tree"><li role="treeitem" aria-level="0">Folder<ul role="group"></ul></li></ul>
    <div role="treeitem">Orphan</div>
    """
    res = audit_tree_aria(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert "tree-missing-label" in rules
    assert "tree-branch-missing-expanded" in rules
    assert "treeitem-invalid-level" in rules
    assert "treeitem-outside-tree" in rules


def test_audit_grid_aria_valid_and_broken():
    ok = """
    <div role="grid" aria-label="Data" aria-rowcount="1">
      <div role="row"><div role="gridcell">A</div></div>
    </div>
    """
    assert audit_grid_aria(ok)["summary"]["passed"] is True

    bad = """
    <div role="grid" aria-rowcount="1">
      <div role="row"><div role="gridcell">1</div></div>
      <div role="row"><div role="gridcell">2</div></div>
    </div>
    <div role="gridcell">Orphan cell</div>
    <div role="row">Orphan row</div>
    """
    res = audit_grid_aria(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert "grid-missing-label" in rules
    assert "grid-rowcount-mismatch" in rules
    assert "gridcell-outside-row" in rules
    assert "row-outside-grid" in rules


def test_audit_collection_widgets_combined():
    res = audit_collection_widgets("<ul><li>OK</li></ul>")
    assert res["summary"]["passed"] is True
    assert res["summary"]["score"] == 100.0


def test_handle_tool_call_and_errors():
    out = handle_tool_call("audit_tree_aria", {"html": '<ul role="tree" aria-label="T"><li role="treeitem">X</li></ul>'})
    assert out["summary"]["passed"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    with pytest.raises(ValueError, match="html must be a string"):
        audit_grid_aria(99)  # type: ignore[arg-type]


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "audit_collection_widgets",
        "--args",
        json.dumps({"html": "<ul><li>Item</li></ul>"}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["summary"]["passed"] is True
