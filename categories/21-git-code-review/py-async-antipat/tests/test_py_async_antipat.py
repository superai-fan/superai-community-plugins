"""Unit tests for py_async_antipat."""

from __future__ import annotations

import json
import pytest

from src.py_async_antipat import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_async_antipatterns,
    detect_blocking_calls,
    find_unawaited_coroutines,
    handle_tool_call,
    main,
    render_async_report,
)

BAD_ASYNC = """import asyncio
import time

async def helper():
    return 1

async def worker():
    time.sleep(2)
    helper()
    asyncio.create_task(helper())
    handle = open("notes.txt")
    return handle
"""

CLEAN_ASYNC = """import asyncio

async def helper():
    await asyncio.sleep(0.1)
    return 1

async def worker():
    result = await helper()
    task = asyncio.create_task(helper())
    await task
    return result
"""


def test_detect_blocking_calls_finds_sleep_and_open() -> None:
    res = detect_blocking_calls(BAD_ASYNC)
    calls = {f["call"] for f in res["findings"]}
    assert "time.sleep" in calls
    assert "open" in calls


def test_find_unawaited_coroutines_ignores_task_and_await() -> None:
    bad = find_unawaited_coroutines(BAD_ASYNC)
    assert bad["unawaited_count"] == 1
    assert bad["findings"][0]["call"] == "helper"

    clean = find_unawaited_coroutines(CLEAN_ASYNC)
    assert clean["unawaited_count"] == 0


def test_audit_async_antipatterns_detects_bare_task() -> None:
    res = audit_async_antipatterns(BAD_ASYNC)
    assert res["passed"] is False
    assert res["bare_task_count"] == 1
    assert res["blocking_count"] == 2
    assert res["unawaited_count"] == 1


def test_clean_async_passes_all_checks() -> None:
    res = audit_async_antipatterns(CLEAN_ASYNC)
    assert res["passed"] is True
    assert res["total_findings"] == 0


def test_render_async_report_markdown() -> None:
    rep = render_async_report(BAD_ASYNC, filename="svc.py")
    assert rep["passed"] is False
    assert "FAIL" in rep["markdown"]
    assert "blocking_call_in_async" in rep["markdown"]


def test_syntax_error_and_empty_source() -> None:
    with pytest.raises(ValueError, match="Syntax error"):
        audit_async_antipatterns("async def broken(:\n  pass")
    with pytest.raises(ValueError):
        audit_async_antipatterns("   ")


def test_unknown_tool_error() -> None:
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-py-async-antipat"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_async_antipatterns", {"source": CLEAN_ASYNC})
    assert out["passed"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
