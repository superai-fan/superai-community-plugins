"""Unit tests for doc-broken-ref plugin."""

from __future__ import annotations

import json

import pytest

from src.doc_broken_ref import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_doc_tree_refs,
    build_ref_graph,
    find_orphan_assets,
    handle_tool_call,
    main,
    render_broken_ref_report,
)

DOCS = {
    "index.md": "See [Guide](guides/setup.md) and ![Logo](assets/logo.svg).\nCheck [Ext](https://example.com).\n",
    "guides/setup.md": "Back to [Home](../index.md).\nBroken [Missing](missing.md).\nCase ![Shot](../assets/Banner.png).\n```md\n[Skip](nope.md)\n```\n",
}
ASSETS = ["assets/logo.svg", "assets/banner.png", "assets/unused.png"]


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-doc-broken-ref"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_doc_tree_refs",
        "find_orphan_assets",
        "build_ref_graph",
        "render_broken_ref_report",
    }


def test_audit_doc_tree_refs_detects_all() -> None:
    res = audit_doc_tree_refs(DOCS, assets=ASSETS)
    assert res["valid"] is False
    assert res["broken_count"] == 1
    assert res["case_mismatch_count"] == 1
    assert res["orphan_assets"] == ["assets/unused.png"]


def test_audit_clean_tree() -> None:
    ok_docs = {"index.md": "[A](a.md) ![L](img/l.svg)", "a.md": "[Home](index.md)"}
    res = audit_doc_tree_refs(ok_docs, assets=["img/l.svg"])
    assert res["valid"] is True
    assert res["warning_count"] == 0


def test_find_orphan_assets() -> None:
    res = find_orphan_assets(DOCS, assets=ASSETS)
    assert res["orphan_count"] == 1
    assert res["orphan_assets"] == ["assets/unused.png"]


def test_build_ref_graph() -> None:
    g = build_ref_graph(DOCS, assets=ASSETS)
    assert g["node_count"] == 5
    assert g["edge_count"] == 5
    assert g["inbound_counts"]["index.md"] == 1


def test_render_broken_ref_report() -> None:
    rep = render_broken_ref_report(DOCS, assets=ASSETS, title="Docs Health")
    assert rep["valid"] is False
    assert "# Docs Health" in rep["markdown"]
    assert "`case_mismatch`" in rep["markdown"]
    assert "`orphan_asset`" in rep["markdown"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="non-empty dict"):
        audit_doc_tree_refs({})


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("find_orphan_assets", {"docs": DOCS, "assets": ASSETS})
    assert res["orphan_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
