"""Unit tests for spec-req-tracer plugin."""

from __future__ import annotations

import json

import pytest

from src.spec_req_tracer import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_trace_gaps,
    build_trace_matrix,
    handle_tool_call,
    main,
    render_matrix_html,
    render_matrix_markdown,
)

REQS = [
    {"id": "REQ-1", "title": "OAuth Login", "priority": "P0"},
    {"id": "REQ-2", "title": "Audit Export <CSV>", "priority": "P1"},
    {"id": "REQ-3", "title": "Dark Mode", "priority": "P2"},
]
DESIGNS = [{"id": "DES-1", "req_ids": ["REQ-1"]}, {"id": "DES-9", "req_ids": ["REQ-99"]}]
APIS = [{"id": "POST /auth/login", "req_ids": ["REQ-1"]}]
TESTS = [{"id": "test_oauth_login", "req_ids": ["REQ-1"]}, {"id": "test_orphan", "req_ids": []}]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-spec-req-tracer"
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_trace_matrix",
        "audit_trace_gaps",
        "render_matrix_markdown",
        "render_matrix_html",
    }


def test_build_trace_matrix_links_and_orphans() -> None:
    res = build_trace_matrix(REQS, designs=DESIGNS, apis=APIS, tests=TESTS)
    s = res["summary"]
    assert s["total_requirements"] == 3
    assert s["full_count"] == 1
    assert s["uncovered_count"] == 2
    assert s["test_coverage_pct"] == pytest.approx(33.33, abs=0.01)
    assert len(res["orphans"]["designs"]) == 1
    assert len(res["orphans"]["tests"]) == 1


def test_audit_trace_gaps_detects_p0_and_ready_state() -> None:
    gaps = audit_trace_gaps(REQS, designs=DESIGNS, apis=APIS, tests=TESTS)
    assert gaps["release_ready"] is False
    assert gaps["gap_count"] == 2
    assert gaps["orphan_count"] == 2

    ready = audit_trace_gaps(
        [{"id": "REQ-1", "title": "Login", "priority": "P0"}],
        designs=[{"id": "DES-1", "req_ids": ["REQ-1"]}],
        tests=[{"id": "test_1", "req_ids": ["REQ-1"]}],
    )
    assert ready["release_ready"] is True
    assert ready["summary"]["weighted_coverage_pct"] == 100.0


def test_audit_trace_gaps_flags_p0_gap() -> None:
    res = audit_trace_gaps([{"id": "REQ-P0", "title": "Core", "priority": "P0"}])
    assert res["critical_p0_gaps"] == ["REQ-P0"]
    assert res["gaps"][0]["severity"] == "high"


def test_render_matrix_markdown() -> None:
    out = render_matrix_markdown(REQS, designs=DESIGNS, apis=APIS, tests=TESTS, title="v2 RTM")
    md = out["markdown"]
    assert "# v2 RTM" in md
    assert "| `REQ-1` | `P0` |" in md
    assert "**FULL**" in md


def test_render_matrix_html_zero_cdn_and_escaped() -> None:
    out = render_matrix_html(REQS, designs=DESIGNS, apis=APIS, tests=TESTS, title="RTM <2026>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "https://" not in doc
    assert "<script" not in doc
    assert "Audit Export &lt;CSV&gt;" in doc
    assert "RTM &lt;2026&gt;" in doc


def test_build_trace_matrix_empty_raises() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        build_trace_matrix([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("build_trace_matrix", {"requirements": REQS, "designs": DESIGNS, "tests": TESTS})
    assert out["summary"]["total_requirements"] == 3
