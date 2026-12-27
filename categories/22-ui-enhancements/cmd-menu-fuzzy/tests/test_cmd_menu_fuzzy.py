"""Unit tests for superai-cmd-menu-fuzzy."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_command_catalog,
    fuzzy_rank_commands,
    group_command_results,
    handle_tool_call,
    highlight_match_html,
)
from src.cmd_menu_fuzzy import main


def _sample_cmds() -> list[dict]:
    return [
        {"id": "git.status", "title": "GitStatus", "category": "Git", "keywords": ["scm", "diff"]},
        {"id": "app.settings", "title": "Open Settings", "category": "App", "usage_count": 20, "last_used_hours": 1},
        {"id": "file.save", "title": "Save File", "category": "File", "usage_count": 2, "last_used_hours": 100},
        {"id": "view.sidebar", "title": "Toggle Sidebar", "category": "View", "keywords": ["panel"]},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-cmd-menu-fuzzy"
    assert [t["name"] for t in TOOL_SPEC] == [
        "fuzzy_rank_commands",
        "highlight_match_html",
        "group_command_results",
        "audit_command_catalog",
    ]


def test_fuzzy_rank_camelcase_and_prefix() -> None:
    res = fuzzy_rank_commands("gs", _sample_cmds())
    assert res["total_matches"] >= 1
    assert res["results"][0]["id"] == "git.status"
    assert res["results"][0]["indices"] == [0, 3]


def test_fuzzy_rank_keyword_and_frecency() -> None:
    kw = fuzzy_rank_commands("panel", _sample_cmds())
    assert kw["results"][0]["id"] == "view.sidebar"
    assert kw["results"][0]["matched_in"] == "keyword:panel"

    empty_q = fuzzy_rank_commands("", _sample_cmds(), frecency_weight=2.0)
    assert empty_q["results"][0]["id"] == "app.settings"


def test_highlight_match_html_xss_safe() -> None:
    res = highlight_match_html("<Git>", [1, 2])
    assert res["html"] == "&lt;<mark>Gi</mark>t&gt;"
    assert res["spans"] == [[1, 3]]


def test_group_command_results() -> None:
    cmds = [
        {"id": "f1", "title": "Save All", "category": "File"},
        {"id": "f2", "title": "Save File", "category": "File"},
        {"id": "e1", "title": "Search Text", "category": "Edit"},
    ]
    res = group_command_results("sa", cmds, per_group_limit=1)
    by_cat = {g["category"]: g for g in res["groups"]}
    assert by_cat["File"]["count"] == 1
    assert by_cat["File"]["items"][0]["title"].startswith("Save")
    assert res["groups"][0]["category"] == "File"


def test_audit_command_catalog_issues() -> None:
    cmds = [
        {"id": "dup", "title": "Open"},
        {"id": "dup", "title": "Open"},
        {"id": "long", "title": "A" * 55, "category": "Misc"},
    ]
    res = audit_command_catalog(cmds)
    rules = {i["rule"] for i in res["issues"]}
    assert res["healthy"] is False
    assert {"duplicate-id", "duplicate-title", "missing-category", "label-too-long"} <= rules


def test_fuzzy_rank_no_matches() -> None:
    res = fuzzy_rank_commands("zzzzzz", _sample_cmds())
    assert res["total_matches"] == 0
    assert res["results"] == []


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("fuzzy_rank_commands", {"query": "save", "commands": _sample_cmds()})
    assert res["results"][0]["id"] == "file.save"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
