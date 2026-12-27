"""Unit tests for code-todo-triage."""

from __future__ import annotations

import json
import pytest

from src.code_todo_triage import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_todo_items,
    handle_tool_call,
    main,
    render_todo_backlog_md,
    summarize_debt_by_tag,
    triage_todo_backlog,
)


FILES = [
    {
        "path": "src/auth/jwt.py",
        "age_days": 200,
        "content": "# FIXME(alice): tighten token expiry security check\n# NOTE: keep helper pure\n",
    },
    {
        "path": "src/ui/theme.js",
        "age_days": 15,
        "content": "// TODO(bob)[UI-42]: align border tokens\n// HACK: fallback width\n",
    },
]


def test_extract_todo_items_parses_owner_and_ticket():
    ext = extract_todo_items(FILES)
    assert ext["item_count"] == 4
    bob = next(i for i in ext["items"] if i["owner"] == "bob")
    assert bob["ticket"] == "UI-42"
    assert bob["has_ticket"] is True
    alice = next(i for i in ext["items"] if i["owner"] == "alice")
    assert alice["has_ticket"] is False


def test_triage_todo_backlog_places_security_fixme_in_p0():
    tri = triage_todo_backlog(FILES)
    assert tri["total_items"] == 4
    assert tri["counts_by_priority"]["P0"] >= 1
    top = tri["items"][0]
    assert top["priority"] == "P0"
    assert top["tag"] == "FIXME"


def test_summarize_debt_by_tag_tracks_missing_tickets():
    st = summarize_debt_by_tag(FILES)
    assert st["actionable_count"] == 3
    assert st["missing_ticket_count"] == 2
    assert st["by_tag"]["FIXME"] == 1
    assert st["by_tag"]["TODO"] == 1


def test_render_todo_backlog_md():
    rep = render_todo_backlog_md(FILES, repo_name="acme-app")
    md = rep["markdown"]
    assert "# Tech-Debt & TODO Backlog: acme-app" in md
    assert "## P0" in md
    assert "UI-42" in md


def test_inline_ticket_detection():
    ext = extract_todo_items([{"path": "a.py", "content": "# TODO: refactor parser PROJ-101\n"}])
    assert ext["items"][0]["ticket"] == "PROJ-101"


def test_empty_files_handled_gracefully():
    assert extract_todo_items([])["item_count"] == 0
    assert summarize_debt_by_tag([])["missing_ticket_pct"] == 0.0


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty 'path'"):
        extract_todo_items([{"content": "# TODO: x"}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("summarize_debt_by_tag", {"files": FILES})
    assert res["total_items"] == 4
    assert PLUGIN_ID == "superai-code-todo-triage"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "extract_todo_items",
        "triage_todo_backlog",
        "summarize_debt_by_tag",
        "render_todo_backlog_md",
    }
