"""Unit tests for md-link-doctor plugin."""

from __future__ import annotations

import json

import pytest

from src.md_link_doctor import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_doc_links,
    extract_doc_anchors,
    find_orphan_docs,
    handle_tool_call,
    main,
    suggest_link_fixes,
)

DOCS = [
    {
        "path": "index.md",
        "markdown": "# Home\nRead [Guide](guide.md#getting-started) and [API](https://api.example.com).\n![Logo](logo.png)",
    },
    {
        "path": "guide.md",
        "markdown": "# Guide\n## Getting Started\nBack to [Home](index.md#home).\n## Notes\nSee `#ignored-in-code`.",
    },
    {
        "path": "orphan.md",
        "markdown": "# Orphan Page\nUnlinked content.",
    },
]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-md-link-doctor"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_doc_anchors",
        "audit_doc_links",
        "find_orphan_docs",
        "suggest_link_fixes",
    }


def test_extract_doc_anchors_gfm_duplicates_and_html_id() -> None:
    md = '# Setup!\n## Setup!\n<a id="custom-top"></a>\n```md\n# Fake\n```'
    res = extract_doc_anchors(md)
    assert res["anchors"] == ["setup", "setup-1", "custom-top"]
    assert res["duplicate_headings"] == ["setup"]
    assert "custom-top" in res["explicit_ids"]


def test_audit_doc_links_clean_set() -> None:
    res = audit_doc_links(DOCS)
    assert res["valid"] is True
    assert res["internal_links_checked"] == 2
    assert res["external_links_skipped"] == 1
    assert res["missing_alt_count"] == 0


def test_audit_doc_links_detects_broken_unsafe_and_alt() -> None:
    bad = [
        {
            "path": "index.md",
            "markdown": "# Intro\n[Missing](guids.md)\n[Typo](#intor)\n[Bad](javascript:void(0))\n![](pic.png)",
        },
        {"path": "guide.md", "markdown": "# Guide"},
    ]
    res = audit_doc_links(bad)
    assert res["valid"] is False
    assert res["broken_count"] == 2
    assert res["unsafe_count"] == 1
    assert res["missing_alt_count"] == 1


def test_find_orphan_docs_default_and_custom_entry() -> None:
    res = find_orphan_docs(DOCS)
    assert res["entry_paths"] == ["index.md"]
    assert res["orphans"] == ["orphan.md"]

    res2 = find_orphan_docs(DOCS, entry_paths=["index.md", "orphan.md"])
    assert res2["orphan_count"] == 0


def test_suggest_link_fixes_fuzzy_matches() -> None:
    broken_docs = [
        {"path": "index.md", "markdown": "# Overview\n[G](guids.md)\n[A](#overveiw)"},
        {"path": "guide.md", "markdown": "# Guide"},
    ]
    sug = suggest_link_fixes(broken_docs, cutoff=0.5)
    assert sug["suggestion_count"] == 2
    candidates = [c for s in sug["suggestions"] for c in s["candidates"]]
    assert "guide.md" in candidates
    assert "#overview" in candidates


def test_audit_doc_links_ignores_code_fences() -> None:
    docs = [{"path": "a.md", "markdown": "```md\n[dead](nope.md)\n```"}]
    res = audit_doc_links(docs)
    assert res["valid"] is True
    assert res["internal_links_checked"] == 0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("find_orphan_docs", {"docs": DOCS})
    assert out["orphans"] == ["orphan.md"]
