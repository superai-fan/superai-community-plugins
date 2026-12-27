"""Unit tests for ci_shard_balancer."""

from __future__ import annotations

import json
import pytest

from src.ci_shard_balancer import (
    PLUGIN_ID,
    TOOL_SPEC,
    balance_ci_shards,
    compare_with_round_robin,
    handle_tool_call,
    main,
    recommend_shard_count,
    render_shard_plan_md,
)

TIMINGS = {
    "tests/a_slow1.py": 40.0,
    "tests/b_slow2.py": 35.0,
    "tests/c_fast1.py": 5.0,
    "tests/d_fast2.py": 5.0,
    "tests/e_med1.py": 15.0,
    "tests/f_med2.py": 10.0,
}


def test_balance_ci_shards_even_split() -> None:
    res = balance_ci_shards(TIMINGS, shard_count=2)
    assert res["makespan_seconds"] == 55.0
    assert res["balance_efficiency_pct"] == 100.0
    assert res["speedup_factor"] == 2.0


def test_balance_ci_shards_includes_new_tests() -> None:
    res = balance_ci_shards(TIMINGS, shard_count=3, new_tests=["tests/new.py"], default_duration_s=3.0)
    assert res["total_tests"] == 7
    all_tests = [t for sh in res["shards"] for t in sh["tests"]]
    assert "tests/new.py" in all_tests


def test_compare_with_round_robin_improves_makespan() -> None:
    comp = compare_with_round_robin(TIMINGS, shard_count=2)
    assert comp["lpt_makespan_s"] <= comp["round_robin_makespan_s"]
    assert comp["time_saved_seconds"] >= 0.0


def test_recommend_shard_count_hits_sla() -> None:
    rec = recommend_shard_count(TIMINGS, target_seconds=50.0, max_shards=6, boot_overhead_s=5.0)
    assert rec["meets_target"] is True
    assert 2 <= rec["recommended_shards"] <= 6


def test_recommend_shard_count_unreachable_returns_best() -> None:
    rec = recommend_shard_count(TIMINGS, target_seconds=10.0, max_shards=4, boot_overhead_s=5.0)
    assert rec["meets_target"] is False


def test_render_shard_plan_md() -> None:
    rep = render_shard_plan_md(TIMINGS, shard_count=2)
    assert "## CI Shard Plan (2 Runners)" in rep["markdown"]
    assert "| #1 |" in rep["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        balance_ci_shards({}, shard_count=2)
    with pytest.raises(ValueError):
        balance_ci_shards(TIMINGS, shard_count=0)
    with pytest.raises(ValueError):
        recommend_shard_count(TIMINGS, target_seconds=0)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-ci-shard-balancer"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("balance_ci_shards", {"timings": TIMINGS, "shard_count": 2})
    assert out["makespan_seconds"] == 55.0

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
