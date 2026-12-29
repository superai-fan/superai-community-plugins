"""Unit tests for sync-backoff-lab."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_backoff_policies,
    compute_backoff_schedule,
    estimate_radio_tail_budget,
    handle_tool_call,
    main,
    simulate_sync_battery,
)


def test_compute_backoff_schedule_deterministic_and_capped() -> None:
    a = compute_backoff_schedule(attempts=6, base_s=2.0, cap_s=20.0, jitter_mode="full", seed=9)
    b = compute_backoff_schedule(attempts=6, base_s=2.0, cap_s=20.0, jitter_mode="full", seed=9)
    assert a["plugin_id"] == PLUGIN_ID
    assert a == b
    assert max(row["sampled_delay_s"] for row in a["schedule"]) <= 20.0
    assert a["schedule"][-1]["max_s"] == 20.0


def test_compute_backoff_schedule_none_is_exact_powers() -> None:
    res = compute_backoff_schedule(attempts=4, base_s=2.0, cap_s=100.0, jitter_mode="none")
    delays = [r["sampled_delay_s"] for r in res["schedule"]]
    assert delays == [2.0, 4.0, 8.0, 16.0]


def test_compare_backoff_policies_beats_none_on_peak() -> None:
    res = compare_backoff_policies(client_count=200, attempt=4, base_s=2.0, cap_s=60.0, seed=5)
    assert len(res["policies"]) == 4
    by_mode = {p["jitter_mode"]: p for p in res["policies"]}
    assert by_mode["none"]["peak_bucket_pct"] == 100.0
    assert by_mode["full"]["peak_bucket_pct"] < by_mode["none"]["peak_bucket_pct"]


def test_simulate_sync_battery_coalescing_reduces_wakes() -> None:
    tight = simulate_sync_battery(duration_hours=6, event_interval_min=5, coalesce_window_min=5, connectivity="good", seed=3)
    batched = simulate_sync_battery(duration_hours=6, event_interval_min=5, coalesce_window_min=30, connectivity="good", seed=3)
    assert batched["wake_count"] < tight["wake_count"]
    assert batched["estimated_mah"] < tight["estimated_mah"]
    assert batched["coalesced_events"] > 0


def test_simulate_sync_battery_flaky_triggers_retries() -> None:
    res = simulate_sync_battery(duration_hours=12, event_interval_min=10, coalesce_window_min=15, connectivity="flaky", seed=11)
    assert res["retry_count"] > 0
    assert res["battery_pct"] > 0.0


def test_estimate_radio_tail_budget_savings() -> None:
    res = estimate_radio_tail_budget(unbatched_wakes_per_day=144, coalesce_factor=6.0)
    assert res["batched_wakes_per_day"] == 24
    assert res["saved_mah"] > 0
    assert res["saved_pct_of_sync_energy"] > 80.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        compute_backoff_schedule(attempts=0)
    with pytest.raises(ValueError):
        simulate_sync_battery(connectivity="satellite")
    with pytest.raises(ValueError):
        estimate_radio_tail_budget(unbatched_wakes_per_day=10, coalesce_factor=0.5)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    out = handle_tool_call("estimate_radio_tail_budget", {"unbatched_wakes_per_day": 48, "coalesce_factor": 2.0})
    assert out["batched_wakes_per_day"] == 24

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
