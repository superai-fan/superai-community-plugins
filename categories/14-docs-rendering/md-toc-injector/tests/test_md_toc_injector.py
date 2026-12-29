"""Unit tests for md-toc-injector plugin."""

from __future__ import annotations

import json

import pytest

from src.md_toc_injector import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_toc_drift,
    extract_headings,
    generate_toc,
    handle_tool_call,
    inject_toc,
    main,
)

SAMPLE_DOC = """# Handbook
## Setup
### Install
## Setup
## 中文章节
```md
## Ignored Inside Fence
```
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-md-toc-injector"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_headings",
        "generate_toc",
        "check_toc_drift",
        "inject_toc",
    }


def test_extract_headings_gfm_duplicates_and_cjk() -> None:
    res = extract_headings(SAMPLE_DOC)
    assert res["heading_count"] == 5
    slugs = [h["slug"] for h in res["headings"]]
    assert slugs == ["handbook", "setup", "install", "setup-1", "中文章节"]
    assert res["duplicate_slugs"] == ["setup"]


def test_generate_toc_unordered_and_ordered() -> None:
    unord = generate_toc(SAMPLE_DOC, min_level=2, max_level=3)
    assert unord["item_count"] == 4
    assert "- [Setup](#setup)" in unord["toc_markdown"]
    assert "  - [Install](#install)" in unord["toc_markdown"]
    assert "- [Setup](#setup-1)" in unord["toc_markdown"]

    ord_toc = generate_toc(SAMPLE_DOC, min_level=2, max_level=3, ordered=True)
    assert "1. [Setup](#setup)" in ord_toc["toc_markdown"]
    assert "  1. [Install](#install)" in ord_toc["toc_markdown"]
    assert "2. [Setup](#setup-1)" in ord_toc["toc_markdown"]


def test_inject_toc_insert_and_replace() -> None:
    ins = inject_toc(SAMPLE_DOC)
    assert ins["action"] == "inserted"
    assert "<!-- TOC -->" in ins["markdown"]
    assert "<!-- /TOC -->" in ins["markdown"]

    rep = inject_toc(ins["markdown"] + "\n## Extra Section\n")
    assert rep["action"] == "replaced"
    assert "[Extra Section](#extra-section)" in rep["markdown"]


def test_check_toc_drift_sync_and_outdated() -> None:
    assert check_toc_drift(SAMPLE_DOC)["has_toc_block"] is False

    synced = inject_toc(SAMPLE_DOC)["markdown"]
    assert check_toc_drift(synced)["in_sync"] is True

    drifted = synced + "\n## New Heading\n"
    chk = check_toc_drift(drifted)
    assert chk["has_toc_block"] is True
    assert chk["in_sync"] is False


def test_invalid_level_range_raises() -> None:
    with pytest.raises(ValueError, match="Invalid min_level"):
        generate_toc(SAMPLE_DOC, min_level=4, max_level=2)


def test_strip_frontmatter_before_headings() -> None:
    doc = "---\ntitle: X\n---\n# Real\n## Sub\n"
    res = extract_headings(doc)
    assert [h["title"] for h in res["headings"]] == ["Real", "Sub"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("generate_toc", {"markdown": SAMPLE_DOC})
    assert out["item_count"] == 4
