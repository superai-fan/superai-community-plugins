"""Unit tests for md-front-migrate plugin."""

from __future__ import annotations

import json

import pytest

from src.md_front_migrate import (
    PLUGIN_ID,
    TOOL_SPEC,
    batch_migrate_docs,
    handle_tool_call,
    list_schema_mappings,
    main,
    migrate_frontmatter,
    validate_target_frontmatter,
)

HUGO_DOC = """---
title: Getting Started
summary: Quick onboarding guide
date: 2026-12-20
weight: 2
aliases: [/start]
tags: [docs, intro]
custom_flag: keep
---
# Getting Started
Hello world.
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-md-front-migrate"
    assert {t["name"] for t in TOOL_SPEC} == {
        "list_schema_mappings",
        "migrate_frontmatter",
        "batch_migrate_docs",
        "validate_target_frontmatter",
    }


def test_list_schema_mappings() -> None:
    m = list_schema_mappings("hugo", "docusaurus")
    assert m["source"] == "hugo"
    assert m["target"] == "docusaurus"
    assert any(row["source_key"] == "weight" and row["target_key"] == "sidebar_position" for row in m["mappings"])


def test_migrate_frontmatter_hugo_to_docusaurus() -> None:
    res = migrate_frontmatter(HUGO_DOC, source="hugo", target="docusaurus", keep_extra=True)
    assert res["migrated"] is True
    assert res["valid_for_target"] is True
    assert "sidebar_position: 2" in res["markdown"]
    assert "description: Quick onboarding guide" in res["markdown"]
    assert "slug: /start" in res["markdown"]
    assert "custom_flag: keep" in res["markdown"]
    assert "--- before (hugo)" in res["diff"]


def test_migrate_frontmatter_hugo_to_astro_drop_extra() -> None:
    res = migrate_frontmatter(HUGO_DOC, source="hugo", target="astro", keep_extra=False)
    assert res["valid_for_target"] is True
    assert "pubDate: 2026-12-20" in res["markdown"]
    assert "custom_flag" in res["dropped"]
    assert "custom_flag" not in res["markdown"]


def test_validate_target_frontmatter_missing_fields() -> None:
    bad = "---\ntitle: Only Title\n---\nBody."
    res = validate_target_frontmatter(bad, target="astro")
    assert res["valid"] is False
    assert "description" in res["missing_fields"]
    assert "pubDate" in res["missing_fields"]


def test_batch_migrate_docs() -> None:
    docs = [{"path": "a.md", "markdown": HUGO_DOC}, {"path": "b.md", "markdown": "# No FM"}]
    res = batch_migrate_docs(docs, source="hugo", target="vitepress")
    assert res["doc_count"] == 2
    assert res["valid_after_count"] == 1
    assert res["total_renames"] >= 1


def test_invalid_site_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported target"):
        migrate_frontmatter(HUGO_DOC, source="hugo", target="jekyll")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("list_schema_mappings", {"source": "hugo", "target": "astro"})
    assert out["target"] == "astro"
