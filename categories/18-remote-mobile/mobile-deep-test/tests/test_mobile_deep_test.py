"""Unit tests for mobile-deep-test."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    find_ambiguous_matches,
    generate_edge_urls,
    handle_tool_call,
    run_route_test_suite,
    validate_param_constraints,
)
from src.mobile_deep_test import main


def _routes() -> list[dict]:
    return [
        {"pattern": "/orders/new", "screen": "OrderCreate"},
        {"pattern": "/orders/:id", "screen": "OrderDetail"},
        {"pattern": "/docs/*", "screen": "DocsPage"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mobile-deep-test"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_edge_urls",
        "run_route_test_suite",
        "find_ambiguous_matches",
        "validate_param_constraints",
    }


def test_generate_edge_urls_matrix() -> None:
    out = generate_edge_urls("/orders/:id")
    assert out["case_count"] >= 8
    kinds = {c["kind"] for c in out["cases"]}
    assert "encoded_broken" in kinds
    assert "double_slash" in kinds
    assert "dot_traversal" in kinds


def test_run_route_test_suite_pass_and_bad_encoding() -> None:
    cases = [
        {"url": "https://app.example.com/orders/new", "expect_screen": "OrderCreate"},
        {"url": "https://app.example.com/orders/42", "expect_screen": "OrderDetail", "expect_params": {"id": "42"}},
        {"url": "https://app.example.com/orders/%ZZ", "expect_matched": False},
        {"url": "https://app.example.com//orders/42", "expect_matched": False},
    ]
    res = run_route_test_suite(_routes(), cases)
    assert res["all_passed"] is True
    assert res["results"][2]["bad_encoding"] is True


def test_find_ambiguous_matches_detects_overlap() -> None:
    res = find_ambiguous_matches(_routes())
    assert res["clean"] is False
    assert any(a["path"] == "/orders/new" for a in res["ambiguities"])


def test_find_ambiguous_matches_clean() -> None:
    disjoint = [
        {"pattern": "/home", "screen": "Home"},
        {"pattern": "/orders/:id", "screen": "Order"},
    ]
    res = find_ambiguous_matches(disjoint)
    assert res["clean"] is True


def test_validate_param_constraints() -> None:
    ok = validate_param_constraints(
        {"id": "1234", "slug": "summer-sale", "tab": "info"},
        {"id": {"type": "int"}, "slug": {"type": "slug"}, "tab": {"enum": ["info", "items"]}},
    )
    assert ok["valid"] is True

    bad = validate_param_constraints(
        {"id": "abc", "tab": "secret"},
        {"id": {"type": "int"}, "tab": {"enum": ["info", "items"]}},
    )
    assert bad["valid"] is False
    assert bad["error_count"] == 2


def test_generate_edge_urls_invalid_pattern() -> None:
    with pytest.raises(ValueError, match="start with '/'"):
        generate_edge_urls("orders/:id")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("generate_edge_urls", {"pattern": "/items/:id"})
    assert res["case_count"] >= 8
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
