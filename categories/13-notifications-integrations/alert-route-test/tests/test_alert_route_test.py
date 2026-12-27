"""Unit tests for alert-route-test."""

from __future__ import annotations

import json

import pytest

from src.alert_route_test import (
    PLUGIN_ID,
    TOOL_SPEC,
    evaluate_alert_route,
    handle_tool_call,
    lint_routing_tree,
    main,
    run_route_test_suite,
    summarize_route_coverage,
)


def _sample_tree() -> dict[str, object]:
    return {
        "receiver": "default-inbox",
        "routes": [
            {"match": {"severity": "critical"}, "receiver": "exec-mirror", "continue": True},
            {
                "match": {"team": "payments"},
                "receiver": "payments-team",
                "routes": [
                    {"match": {"severity": "critical"}, "receiver": "payments-pager"},
                ],
            },
            {"match_re": {"service": "auth-.*"}, "receiver": "security-ops"},
        ],
    }


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-alert-route-test"
    assert [t["name"] for t in TOOL_SPEC] == [
        "evaluate_alert_route",
        "run_route_test_suite",
        "lint_routing_tree",
        "summarize_route_coverage",
    ]


def test_evaluate_route_continue_fanout_and_nested() -> None:
    res = evaluate_alert_route({"severity": "critical", "team": "payments"}, _sample_tree())
    assert res["matched_receivers"] == ["exec-mirror", "payments-pager"]
    assert res["fanout_count"] == 2

    sec = evaluate_alert_route({"service": "auth-gateway"}, _sample_tree())
    assert sec["matched_receivers"] == ["security-ops"]

    fallback = evaluate_alert_route({"team": "misc"}, _sample_tree())
    assert fallback["matched_receivers"] == ["default-inbox"]


def test_run_route_test_suite_pass_and_fail() -> None:
    cases = [
        {"name": "payments_crit", "labels": {"severity": "critical", "team": "payments"}, "expected_receivers": ["exec-mirror", "payments-pager"]},
        {"name": "auth_regex", "labels": {"service": "auth-api"}, "expected_receiver": "security-ops"},
        {"name": "wrong_expectation", "labels": {"team": "misc"}, "expected_receiver": "payments-team"},
    ]
    res = run_route_test_suite(_sample_tree(), cases)
    assert res["total_cases"] == 3
    assert res["passed_count"] == 2
    assert res["failed_count"] == 1
    assert res["all_passed"] is False


def test_lint_routing_tree_catches_shadowed_and_bad_regex() -> None:
    bad_tree = {
        "receiver": "default",
        "routes": [
            {"match": {"team": "core"}, "receiver": "core-a"},
            {"match": {"team": "core", "severity": "high"}, "receiver": "core-b"},
            {"match_re": {"svc": "[unclosed"}, "receiver": "ghost-rec"},
        ],
    }
    res = lint_routing_tree(bad_tree, defined_receivers=["default", "core-a", "core-b"])
    assert res["valid"] is False
    assert any("undefined receiver" in e for e in res["errors"])
    assert any("invalid regex" in e for e in res["errors"])
    assert any("shadowed" in w for w in res["warnings"])


def test_summarize_route_coverage() -> None:
    cov = summarize_route_coverage(
        _sample_tree(),
        [
            {"labels": {"severity": "critical", "team": "payments"}},
            {"labels": {"team": "misc"}},
        ],
    )
    assert cov["total_alerts"] == 2
    assert "security-ops" in cov["uncovered_receivers"]
    assert cov["route_coverage_pct"] > 50.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty receiver"):
        evaluate_alert_route({}, {"routes": []})


def test_lint_valid_tree() -> None:
    res = lint_routing_tree(_sample_tree(), defined_receivers=["default-inbox", "exec-mirror", "payments-team", "payments-pager", "security-ops"])
    assert res["valid"] is True
    assert res["warnings"] == []


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("evaluate_alert_route", {"labels": {"team": "misc"}, "tree": _sample_tree()})
    assert out["ok"] is True
    assert out["result"]["matched_receivers"] == ["default-inbox"]

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
