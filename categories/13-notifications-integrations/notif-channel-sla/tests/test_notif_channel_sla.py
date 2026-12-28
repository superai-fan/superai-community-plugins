"""Unit tests for superai-notif-channel-sla."""

from __future__ import annotations

import pytest

from src.notif_channel_sla import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_failover_loops,
    evaluate_fallback_chain,
    handle_tool_call,
    main,
    recommend_channel_order,
    render_fallback_map_md,
)


def _sample_chain():
    return [
        {"name": "push", "success_rate": 0.90, "p95_seconds": 3, "timeout_seconds": 5, "cost_usd": 0.001},
        {"name": "chat", "success_rate": 0.95, "p95_seconds": 4, "timeout_seconds": 6, "cost_usd": 0.002},
        {"name": "email", "success_rate": 0.99, "p95_seconds": 15, "timeout_seconds": 20, "cost_usd": 0.005},
    ]


def test_evaluate_fallback_chain_math():
    res = evaluate_fallback_chain(_sample_chain(), target_sla=0.999)
    assert res["composite_delivery_rate"] == pytest.approx(0.99995, abs=1e-6)
    assert res["sla_met"] is True
    assert res["worst_case_latency_seconds"] == 26.0
    assert res["expected_cost_usd"] < 0.002


def test_evaluate_fallback_chain_misses_sla():
    res = evaluate_fallback_chain(
        [{"name": "only-push", "success_rate": 0.95, "p95_seconds": 2, "cost_usd": 0.001}],
        target_sla=0.999,
    )
    assert res["sla_met"] is False
    assert res["residual_drop_pct"] == 5.0


def test_detect_failover_loops_and_dangling():
    routes = [
        {"name": "push", "fallback_to": "chat"},
        {"name": "chat", "fallback_to": "push"},
        {"name": "email", "fallback_to": "ghost"},
    ]
    res = detect_failover_loops(routes)
    assert res["has_loops"] is True
    assert res["cycles"][0][0] == res["cycles"][0][-1]
    assert res["dangling_targets"] == [{"from_channel": "email", "missing_channel": "ghost"}]


def test_detect_failover_loops_clean():
    routes = [
        {"name": "push", "fallback_to": "email"},
        {"name": "email", "fallback_to": ""},
    ]
    res = detect_failover_loops(routes)
    assert res["has_loops"] is False
    assert res["dangling_targets"] == []


def test_recommend_channel_order_puts_cheapest_first():
    rec = recommend_channel_order(_sample_chain(), target_sla=0.999)
    assert rec["permutations_evaluated"] == 6
    assert rec["recommended"]["order"][0] == "push"
    assert rec["recommended"]["sla_met"] is True


def test_render_fallback_map_md():
    doc = render_fallback_map_md(_sample_chain(), title="Alert Route SLA")
    assert "# Alert Route SLA" in doc["markdown"]
    assert "`push -> chat -> email`" in doc["markdown"]
    assert "**PASS**" in doc["markdown"]


def test_validation_errors():
    with pytest.raises(ValueError):
        evaluate_fallback_chain([])
    with pytest.raises(ValueError):
        evaluate_fallback_chain([{"name": "a", "success_rate": 1.2}])
    with pytest.raises(ValueError):
        recommend_channel_order([{"name": f"c{i}"} for i in range(7)])


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-notif-channel-sla"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("evaluate_fallback_chain", {"chain": _sample_chain()})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
