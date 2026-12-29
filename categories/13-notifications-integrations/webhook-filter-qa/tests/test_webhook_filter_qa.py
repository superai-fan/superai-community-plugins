"""Unit tests for superai-webhook-filter-qa."""

from __future__ import annotations

import pytest

from src.webhook_filter_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_duplicate_deliveries,
    evaluate_subscription_filters,
    handle_tool_call,
    main,
    optimize_filter_list,
    render_filter_audit_md,
)


def _catalog():
    return ["order.created", "order.paid", "order.refunded", "user.signup", "alert.opened"]


def test_evaluate_subscription_filters_dead_and_wildcard():
    subs = [
        {"id": "s-all", "endpoint": "https://hooks.example.org/all", "patterns": ["*"]},
        {"id": "s-dead", "endpoint": "https://hooks.example.org/dead", "patterns": ["invoice.*"]},
    ]
    res = evaluate_subscription_filters(_catalog(), subs)
    assert len(res["broad_wildcards"]) == 1
    assert res["dead_patterns"] == [{"subscription_id": "s-dead", "pattern": "invoice.*"}]
    assert res["health_score"] < 100


def test_evaluate_with_exclusions_and_uncovered():
    subs = [
        {
            "id": "s-ord",
            "endpoint": "https://hooks.example.org/ord",
            "patterns": ["order.*"],
            "exclude": ["order.refunded"],
        }
    ]
    res = evaluate_subscription_filters(_catalog(), subs)
    assert res["subscriptions"][0]["matched_events"] == ["order.created", "order.paid"]
    assert "order.refunded" in res["uncovered_events"]


def test_detect_duplicate_deliveries_same_endpoint():
    subs = [
        {"id": "s1", "endpoint": "https://hooks.example.org/main", "patterns": ["order.*"]},
        {"id": "s2", "endpoint": "https://hooks.example.org/main", "patterns": ["order.paid"]},
    ]
    dup = detect_duplicate_deliveries(_catalog(), subs)
    assert dup["has_duplicates"] is True
    assert dup["duplicate_count"] == 1
    assert dup["overlaps"][0]["event"] == "order.paid"


def test_no_duplicate_for_distinct_endpoints():
    subs = [
        {"id": "s1", "endpoint": "https://hooks.example.org/a", "patterns": ["order.paid"]},
        {"id": "s2", "endpoint": "https://hooks.example.org/b", "patterns": ["order.paid"]},
    ]
    assert detect_duplicate_deliveries(_catalog(), subs)["has_duplicates"] is False


def test_optimize_filter_list_prunes_dead_and_shadowed():
    res = optimize_filter_list(_catalog(), ["order.*", "order.paid", "ghost.*", "user.signup"])
    assert res["removed_dead"] == ["ghost.*"]
    assert res["removed_redundant"] == ["order.paid"]
    assert set(res["optimized_patterns"]) == {"order.*", "user.signup"}


def test_render_filter_audit_md():
    subs = [
        {"id": "s1", "endpoint": "https://hooks.example.org/a", "patterns": ["order.*", "nope.*"]},
        {"id": "s2", "endpoint": "https://hooks.example.org/a", "patterns": ["order.paid"]},
    ]
    doc = render_filter_audit_md(_catalog(), subs, title="Filter QA")
    assert "# Filter QA" in doc["markdown"]
    assert "## Dead Patterns" in doc["markdown"]
    assert "## Duplicate Deliveries" in doc["markdown"]


def test_validation_errors():
    with pytest.raises(ValueError):
        evaluate_subscription_filters([], [{"id": "s1", "patterns": ["*"]}])
    with pytest.raises(ValueError):
        optimize_filter_list(_catalog(), [])


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-webhook-filter-qa"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("optimize_filter_list", {"catalog": _catalog(), "patterns": ["order.*", "order.paid"]})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
