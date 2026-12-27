"""Unit tests for superai-css-container-qa."""

from __future__ import annotations

import json

import pytest

from src.css_container_qa import (
    PLUGIN_ID,
    audit_breakpoint_list,
    audit_responsive_css,
    build_coverage_map,
    extract_queries,
    handle_tool_call,
    main,
)

CLEAN_CSS = """
.card-wrap {
  container-type: inline-size;
  container-name: card;
}
@container card (min-width: 30rem) {
  .card { display: flex; }
}
@media (min-width: 768px) {
  .layout { gap: 24px; }
}
"""


def test_extract_queries_converts_rem_to_px() -> None:
    ext = extract_queries(CLEAN_CSS)
    assert ext["query_count"] == 2
    cq = ext["queries"][0]
    assert cq["kind"] == "container"
    assert cq["container_name"] == "card"
    assert cq["min_px"] == 480.0


def test_audit_responsive_css_clean_scores_100() -> None:
    res = audit_responsive_css(CLEAN_CSS)
    assert res["score"] == 100
    assert res["container_query_count"] == 1
    assert res["media_query_count"] == 1


def test_audit_flags_missing_container_type_and_contradiction() -> None:
    bad = """
    @container sidebar (min-width: 400px) { .a { color: red; } }
    @media (min-width: 900px) and (max-width: 600px) { .b { color: blue; } }
    """
    res = audit_responsive_css(bad)
    codes = {f["code"] for f in res["findings"]}
    assert "missing_container_type" in codes
    assert "undeclared_container_name" in codes
    assert "contradictory_range" in codes
    assert res["score"] < 50


def test_audit_detects_boundary_collision() -> None:
    css = "@media (max-width: 768px) { .a { display: none; } } @media (min-width: 768px) { .b { display: block; } }"
    res = audit_responsive_css(css)
    assert res["boundary_collisions"] == 1
    assert any(f["code"] == "boundary_collision" for f in res["findings"])


def test_audit_breakpoint_list() -> None:
    res = audit_breakpoint_list([640, 680, 680, 1440])
    assert res["duplicates"] == [680.0]
    assert len(res["tight_pairs"]) == 1
    assert len(res["large_gaps"]) == 1
    assert res["has_mobile_tier"] is True
    assert res["has_desktop_tier"] is True


def test_build_coverage_map() -> None:
    cov = build_coverage_map(CLEAN_CSS, sample_widths_px=[360, 500, 1024])
    assert cov["coverage"]["360px"] == []
    assert len(cov["coverage"]["500px"]) == 1
    assert len(cov["coverage"]["1024px"]) == 2


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        extract_queries("")
    with pytest.raises(ValueError):
        audit_breakpoint_list([])
    with pytest.raises(ValueError):
        audit_breakpoint_list([-10])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("audit_responsive_css", {"css": CLEAN_CSS})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
