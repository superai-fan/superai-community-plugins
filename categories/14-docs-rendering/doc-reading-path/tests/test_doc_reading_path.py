"""Unit tests for doc-reading-path plugin."""

from __future__ import annotations

import json

import pytest

from src.doc_reading_path import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_reading_path,
    handle_tool_call,
    main,
    render_curriculum_markdown,
    render_dependency_mermaid,
    validate_doc_graph,
)

DOCS = [
    {"id": "intro", "title": "Quickstart", "level": "beginner", "minutes": 5},
    {"id": "auth", "title": "Authentication", "requires": ["intro"], "level": "beginner", "minutes": 10},
    {"id": "sdk", "title": "SDK Patterns", "requires": ["auth"], "level": "intermediate", "minutes": 20},
    {"id": "faq", "title": "FAQ", "level": "intermediate", "minutes": 8},
]


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-doc-reading-path"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_doc_graph",
        "build_reading_path",
        "render_curriculum_markdown",
        "render_dependency_mermaid",
    }


def test_validate_doc_graph_clean() -> None:
    res = validate_doc_graph(DOCS)
    assert res["valid"] is True
    assert res["cycle_nodes"] == []


def test_validate_doc_graph_cycle_and_missing() -> None:
    cyclic = [
        {"id": "a", "title": "A", "requires": ["b", "ghost"]},
        {"id": "b", "title": "B", "requires": ["a"]},
    ]
    res = validate_doc_graph(cyclic)
    assert res["valid"] is False
    assert sorted(res["cycle_nodes"]) == ["a", "b"]
    codes = {i["code"] for i in res["issues"]}
    assert {"dependency_cycle", "missing_prerequisite"}.issubset(codes)


def test_build_reading_path_full_and_pruned() -> None:
    full = build_reading_path(DOCS)
    assert full["step_count"] == 4
    assert full["total_minutes"] == 43
    ids = [s["id"] for s in full["path"]]
    assert ids.index("intro") < ids.index("auth") < ids.index("sdk")

    pruned = build_reading_path(DOCS, target_id="sdk")
    assert pruned["step_count"] == 3
    assert [s["id"] for s in pruned["path"]] == ["intro", "auth", "sdk"]


def test_render_curriculum_markdown() -> None:
    out = render_curriculum_markdown(DOCS, target_id="auth", title="Onboarding")
    assert "# Onboarding" in out["markdown"]
    assert "Total Time:** 15 min" in out["markdown"]


def test_render_dependency_mermaid() -> None:
    out = render_dependency_mermaid(DOCS)
    assert out["node_count"] == 4
    assert out["edge_count"] == 2
    assert "flowchart LR" in out["mermaid"]
    assert "intro --> auth" in out["mermaid"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        validate_doc_graph([])
    with pytest.raises(ValueError, match="Unknown target_id"):
        build_reading_path(DOCS, target_id="nope")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_reading_path", {"docs": DOCS})
    assert res["total_minutes"] == 43
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
