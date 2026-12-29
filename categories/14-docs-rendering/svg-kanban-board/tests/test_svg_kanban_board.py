"""Unit tests for svg-kanban-board plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.svg_kanban_board import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_board_metrics,
    handle_tool_call,
    main,
    render_kanban_markdown,
    render_kanban_svg,
    validate_kanban_board,
)

SAMPLE_BOARD = {
    "title": "Q4 Release Board",
    "sprint": "Sprint 14",
    "columns": [
        {"id": "todo", "title": "To Do", "wip_limit": 3},
        {"id": "doing", "title": "In Progress", "wip_limit": 1},
        {"id": "done", "title": "Done", "done": True},
    ],
    "cards": [
        {"id": "K-1", "title": "Design <API> schema", "column": "doing", "assignee": "alice", "points": 5, "priority": "high", "lane": "Backend", "tags": ["api"]},
        {"id": "K-2", "title": "Fix timeout retry bug", "column": "doing", "assignee": "bob", "points": 3, "priority": "critical", "lane": "Backend", "blocked": True, "blocked_reason": "awaiting staging"},
        {"id": "K-3", "title": "Ship release notes", "column": "done", "assignee": "carol", "points": 2, "priority": "low", "lane": "Docs"},
    ],
}


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-svg-kanban-board"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_kanban_board",
        "render_kanban_svg",
        "render_kanban_markdown",
        "compute_board_metrics",
    }


def test_validate_board_flags_wip_and_blocked() -> None:
    res = validate_kanban_board(SAMPLE_BOARD)
    assert res["valid"] is True
    assert res["overflow_columns"] == ["doing"]
    assert res["blocked_cards"] == ["K-2"]
    assert res["warning_count"] == 2


def test_validate_board_catches_errors() -> None:
    bad = {
        "columns": [{"id": "todo", "title": "To Do"}],
        "cards": [
            {"id": "X-1", "title": "One", "column": "todo", "points": -1},
            {"id": "X-1", "title": "Two", "column": "ghost"},
        ],
    }
    res = validate_kanban_board(bad)
    assert res["valid"] is False
    assert res["error_count"] == 3


def test_render_svg_valid_xml_and_escaped() -> None:
    out = render_kanban_svg(SAMPLE_BOARD, theme="dark", group_by_lane=True)
    assert out["theme"] == "dark"
    assert out["overflow_columns"] == ["doing"]
    root = ET.fromstring(out["svg"])
    assert root.tag.endswith("svg")
    assert "&lt;API&gt;" in out["svg"]
    assert "BLOCKED" in out["svg"]
    assert "<script" not in out["svg"].lower()


def test_render_svg_invalid_theme_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_kanban_svg(SAMPLE_BOARD, theme="neon")


def test_render_kanban_markdown() -> None:
    out = render_kanban_markdown(SAMPLE_BOARD)
    assert out["total_cards"] == 3
    assert "In Progress (!)" in out["markdown"]
    assert "BLOCKED: awaiting staging" in out["markdown"]


def test_compute_board_metrics() -> None:
    m = compute_board_metrics(SAMPLE_BOARD)
    assert m["total_points"] == 10.0
    assert m["done_points"] == 2.0
    assert m["completion_ratio"] == 0.2
    assert m["points_by_assignee"] == {"alice": 5.0, "bob": 3.0, "carol": 2.0}


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_board_metrics", {"board": SAMPLE_BOARD})
    assert res["blocked_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert len(parsed) == 4
