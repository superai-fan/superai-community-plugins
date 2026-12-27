"""Unit tests for doc-glossary-diff plugin."""

from __future__ import annotations

import json

import pytest

from src.doc_glossary_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_term_renames,
    diff_glossaries,
    handle_tool_call,
    main,
    parse_glossary_markdown,
    render_glossary_changelog,
)

OLD = [
    {"term": "Bot", "definition": "Automated conversational assistant.", "aliases": []},
    {"term": "Quota", "definition": "Monthly API call limit.", "aliases": ["Cap"]},
    {"term": "LegacyTag", "definition": "Deprecated XML marker.", "aliases": []},
]

NEW = [
    {"term": "Agent", "definition": "Automated conversational assistant.", "aliases": ["Bot"]},
    {"term": "Quota", "definition": "Hourly and monthly API call limit.", "aliases": ["Limit"]},
    {"term": "Sandbox", "definition": "Isolated test environment.", "aliases": []},
]


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-doc-glossary-diff"
    assert {t["name"] for t in TOOL_SPEC} == {
        "diff_glossaries",
        "parse_glossary_markdown",
        "detect_term_renames",
        "render_glossary_changelog",
    }


def test_diff_glossaries_detects_all_changes() -> None:
    d = diff_glossaries(OLD, NEW)
    assert d["rename_count"] == 1
    assert d["renames"][0]["old_term"] == "Bot"
    assert d["renames"][0]["new_term"] == "Agent"
    assert d["added_count"] == 1
    assert d["removed_count"] == 1
    assert d["redefined_count"] == 1
    assert d["alias_change_count"] == 1


def test_detect_term_renames_by_similarity() -> None:
    res = detect_term_renames(
        [{"term": "Worker", "definition": "Background job executor service node."}],
        [{"term": "Runner", "definition": "Background job executor service process."}],
        threshold=0.72,
    )
    assert res["rename_count"] == 1
    assert res["renames"][0]["via_alias"] is False


def test_parse_glossary_markdown() -> None:
    md = "| Term | Definition | Aliases |\n| --- | --- | --- |\n| **SLA** | Uptime target | SLO, Target |\n"
    res = parse_glossary_markdown(md)
    assert res["term_count"] == 1
    assert res["terms"][0]["term"] == "SLA"
    assert res["terms"][0]["aliases"] == ["SLO", "Target"]


def test_render_glossary_changelog() -> None:
    out = render_glossary_changelog(OLD, NEW, "1.0", "2.0")
    assert out["has_changes"] is True
    assert "# Glossary Changelog (1.0 -> 2.0)" in out["markdown"]
    assert "`Bot` -> `Agent`" in out["markdown"]
    assert "~~LegacyTag~~" in out["markdown"]


def test_identical_glossaries_no_changes() -> None:
    out = render_glossary_changelog(OLD, OLD)
    assert out["has_changes"] is False


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="threshold must be"):
        detect_term_renames(OLD, NEW, threshold=0.0)
    with pytest.raises(ValueError, match="must be a list"):
        diff_glossaries("bad", NEW)  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("diff_glossaries", {"old_terms": OLD, "new_terms": NEW})
    assert res["rename_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
