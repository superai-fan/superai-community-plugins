"""Unit tests for test_pyramid_audit."""

from __future__ import annotations

import json
import pytest

from src.test_pyramid_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_test_pyramid,
    flag_slow_tests,
    handle_tool_call,
    main,
    plan_ci_shards,
    render_pyramid_report,
)

HEALTHY_SUITE = [
    {"id": "tests/unit/test_a.py", "duration": 0.2},
    {"id": "tests/unit/test_b.py", "duration": 0.3},
    {"id": "tests/unit/test_c.py", "duration": 0.1},
    {"id": "tests/unit/test_d.py", "duration": 0.2},
    {"id": "tests/unit/test_e.py", "duration": 2.4},
    {"id": "tests/unit/test_f.py", "duration": 0.4},
    {"id": "tests/unit/test_g.py", "duration": 0.2},
    {"id": "tests/integration/test_db.py", "duration": 4.0},
    {"id": "tests/integration/test_api.py", "duration": 3.5},
    {"id": "tests/e2e/test_checkout.py", "duration": 12.0},
]


def test_analyze_test_pyramid_healthy() -> None:
    res = analyze_test_pyramid(HEALTHY_SUITE)
    assert res["shape"] == "pyramid"
    assert res["healthy"] is True
    assert res["counts"] == {"unit": 7, "integration": 2, "e2e": 1}
    assert res["balance_score"] == 100.0


def test_analyze_test_pyramid_ice_cream_cone() -> None:
    bad = [
        {"id": "tests/e2e/test_1.py", "duration": 10},
        {"id": "tests/e2e/test_2.py", "duration": 10},
        {"id": "tests/unit/test_1.py", "duration": 0.1},
    ]
    res = analyze_test_pyramid(bad)
    assert res["shape"] == "ice_cream_cone"
    assert res["healthy"] is False


def test_flag_slow_tests_detects_slow_unit() -> None:
    res = flag_slow_tests(HEALTHY_SUITE, unit_limit_s=1.0)
    assert res["slow_count"] == 1
    assert res["slow_tests"][0]["id"] == "tests/unit/test_e.py"


def test_plan_ci_shards_balances_durations() -> None:
    res = plan_ci_shards(HEALTHY_SUITE, shard_count=2)
    assert res["shard_count"] == 2
    assert res["speedup_factor"] >= 1.5
    all_ids = [t for sh in res["shards"] for t in sh["tests"]]
    assert len(all_ids) == len(HEALTHY_SUITE)


def test_render_pyramid_report_markdown() -> None:
    res = render_pyramid_report(HEALTHY_SUITE, shard_count=2)
    assert "## Test Pyramid Audit Report" in res["markdown"]
    assert "HEALTHY" in res["markdown"]
    assert "Slow Test Offenders" in res["markdown"]


def test_explicit_tier_override() -> None:
    res = analyze_test_pyramid([{"id": "custom.py", "tier": "e2e", "duration": 5.0}])
    assert res["counts"]["e2e"] == 1


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        analyze_test_pyramid([])
    with pytest.raises(ValueError):
        plan_ci_shards(HEALTHY_SUITE, shard_count=0)
    with pytest.raises(ValueError):
        analyze_test_pyramid([{"id": "x", "duration": -1}])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-test-pyramid-audit"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("plan_ci_shards", {"tests": HEALTHY_SUITE, "shard_count": 3})
    assert out["shard_count"] == 3

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
