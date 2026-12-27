"""Unit tests for cross_os_make_gen."""

from __future__ import annotations

import json
import pytest

from src.cross_os_make_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    plan_execution_order,
    render_makefile,
    render_posix_runner,
    validate_task_graph,
)


def test_render_makefile_with_vars_phony_and_help() -> None:
    out = render_makefile(
        tasks=[
            {"name": "lint", "desc": "Run linter", "cmds": ["ruff check ."]},
            {"name": "test", "desc": "Run tests", "deps": ["lint"], "cmds": ["pytest -q"]},
        ],
        variables={"PYTHON": "python3"},
    )
    mk = out["makefile"]
    assert out["default_goal"] == "help"
    assert out["phony_targets"] == ["help", "lint", "test"]
    assert "PYTHON ?= python3" in mk
    assert ".PHONY: help lint test" in mk
    assert "test: lint ## Run tests" in mk
    assert "\tpytest -q" in mk


def test_render_posix_runner_expands_deps() -> None:
    out = render_posix_runner(
        tasks=[
            {"name": "lint", "cmds": ["echo lint"]},
            {"name": "build", "deps": ["lint"], "cmds": ["echo build"]},
        ],
        variables={"MODE": "release"},
    )
    script = out["script"]
    assert script.startswith("#!/bin/sh\nset -eu\n")
    assert "export MODE" in script
    assert script.index("echo lint") < script.index("echo build")


def test_validate_task_graph_detects_missing_and_cycle() -> None:
    cyc = validate_task_graph(
        [
            {"name": "a", "deps": ["b"], "cmds": ["echo a"]},
            {"name": "b", "deps": ["a"], "cmds": ["echo b"]},
        ]
    )
    assert cyc["status"] == "fail"
    assert cyc["cycle"] is not None
    assert {f["code"] for f in cyc["findings"]} >= {"CIRCULAR_DEPENDENCY"}

    miss = validate_task_graph([{"name": "build", "deps": ["ghost"], "cmds": ["echo x"]}])
    assert miss["status"] == "fail"
    assert {f["code"] for f in miss["findings"]} >= {"MISSING_DEPENDENCY"}


def test_validate_task_graph_flags_dup_and_bad_name() -> None:
    rep = validate_task_graph(
        [
            {"name": "ok", "cmds": ["echo 1"]},
            {"name": "ok", "cmds": ["echo 2"]},
            {"name": "bad name", "cmds": ["echo 3"]},
        ]
    )
    codes = {f["code"] for f in rep["findings"]}
    assert "DUPLICATE_TASK_NAME" in codes
    assert "INVALID_TASK_NAME" in codes


def test_plan_execution_order_diamond_dag() -> None:
    tasks = [
        {"name": "base", "cmds": ["echo base"]},
        {"name": "a", "deps": ["base"], "cmds": ["echo a"]},
        {"name": "b", "deps": ["base"], "cmds": ["echo b"]},
        {"name": "all", "deps": ["a", "b"], "cmds": ["echo all"]},
    ]
    plan = plan_execution_order(tasks, "all")
    assert plan["order"] == ["base", "a", "b", "all"]
    assert plan["step_count"] == 4


def test_render_makefile_rejects_invalid_graph() -> None:
    with pytest.raises(ValueError, match="invalid task graph"):
        render_makefile([{"name": "a", "deps": ["missing"], "cmds": ["echo a"]}])


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("validate_task_graph", {"tasks": [{"name": "hi", "cmds": ["echo hi"]}]})
    assert out["status"] == "pass"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-cross-os-make-gen"
    assert len(TOOL_SPEC) == 4
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
