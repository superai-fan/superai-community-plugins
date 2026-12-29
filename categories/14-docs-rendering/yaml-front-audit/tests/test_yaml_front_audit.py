"""Unit tests for yaml-front-audit plugin."""

from __future__ import annotations

import json

import pytest

from src.yaml_front_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_docs_metadata,
    build_metadata_index,
    handle_tool_call,
    main,
    parse_yaml_frontmatter,
    validate_frontmatter_schema,
)

DOC_OK = """---
title: Getting Started Guide
slug: getting-started
date: 2026-12-20
draft: false
tags:
  - guide
  - onboarding
author:
  name: Docs Team
---
# Welcome
Hello world.
"""

DOC_DRAFT = """---
title: Roadmap Notes
slug: roadmap-notes
date: 2026-12-26
draft: true
tags: [Guide, planning]
---
Draft content.
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-yaml-front-audit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_yaml_frontmatter",
        "validate_frontmatter_schema",
        "audit_docs_metadata",
        "build_metadata_index",
    }


def test_parse_yaml_frontmatter_types_and_nested() -> None:
    res = parse_yaml_frontmatter(DOC_OK)
    assert res["has_frontmatter"] is True
    assert res["metadata"]["draft"] is False
    assert res["metadata"]["tags"] == ["guide", "onboarding"]
    assert res["metadata"]["author"]["name"] == "Docs Team"
    assert res["body"].startswith("# Welcome")


def test_parse_yaml_frontmatter_warnings() -> None:
    bad = "---\ntitle: One\ntitle: Two\n\tindented: 1\n---\nBody"
    res = parse_yaml_frontmatter(bad)
    assert any("duplicate key" in w for w in res["warnings"])
    assert any("tab character" in w for w in res["warnings"])

    unclosed = "---\ntitle: Oops\nBody without end"
    assert parse_yaml_frontmatter(unclosed)["has_frontmatter"] is False


def test_validate_frontmatter_schema_valid_and_invalid() -> None:
    assert validate_frontmatter_schema(DOC_OK)["valid"] is True

    bad = "---\nslug: Bad_Slug!\ndate: 2026-13-45\ntags: wrong\n---\nText"
    res = validate_frontmatter_schema(bad)
    assert res["valid"] is False
    joined = " ".join(res["errors"])
    assert "Missing required field 'title'" in joined
    assert "kebab-case" in joined
    assert "YYYY-MM-DD" in joined
    assert "type 'list'" in joined


def test_validate_frontmatter_custom_enum_schema() -> None:
    schema = {"required": ["status"], "enums": {"status": ["stable", "beta"]}}
    ok = validate_frontmatter_schema("---\nstatus: stable\n---\nHi", schema=schema)
    bad = validate_frontmatter_schema("---\nstatus: alpha\n---\nHi", schema=schema)
    assert ok["valid"] is True
    assert bad["valid"] is False


def test_audit_docs_metadata_duplicates_and_tag_drift() -> None:
    docs = [
        {"path": "a.md", "markdown": DOC_OK},
        {"path": "b.md", "markdown": DOC_DRAFT},
        {"path": "c.md", "markdown": DOC_OK},
    ]
    res = audit_docs_metadata(docs)
    assert res["valid"] is False
    assert "getting-started" in res["duplicate_slugs"]
    assert "guide" in res["tag_casing_drift"]
    assert res["draft_count"] == 1


def test_build_metadata_index_draft_filtering() -> None:
    docs = [{"path": "a.md", "markdown": DOC_OK}, {"path": "b.md", "markdown": DOC_DRAFT}]
    pub_only = build_metadata_index(docs, include_drafts=False)
    assert pub_only["indexed_count"] == 1
    assert pub_only["draft_count"] == 1

    all_docs = build_metadata_index(docs, include_drafts=True)
    assert all_docs["indexed_count"] == 2
    assert all_docs["tag_counts"]["guide"] == 2
    assert all_docs["entries"][0]["slug"] == "roadmap-notes"


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("validate_frontmatter_schema", {"markdown": DOC_OK})
    assert out["valid"] is True
