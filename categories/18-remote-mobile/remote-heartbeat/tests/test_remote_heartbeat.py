"""Unit tests for remote-heartbeat."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_heartbeat_detectors,
    compute_phi_score,
    handle_tool_call,
    main,
    simulate_failure_detector,
    tune_heartbeat_lease,
)


def _steady_trace() -> list[float]:
    return [0.0, 1000.0, 2050.0, 3000.0, 4100.0, 5050.0, 6000.0, 7050.0, 8000.0]


def test_compute_phi_score_increases_with_silence() -> None:
    intervals = [1000.0, 980.0, 1020.0, 990.0, 1010.0]
    low = compute_phi_score(intervals, elapsed_ms=1000.0)
    high = compute_phi_score(intervals, elapsed_ms=2000.0)
    assert low["plugin_id"] == PLUGIN_ID
    assert low["state"] == "healthy"
    assert high["phi"] > low["phi"]
    assert high["state"] == "down"


def test_simulate_fixed_timeout_detects_crash() -> None:
    res = simulate_failure_detector(
        _steady_trace(),
        detector="fixed_timeout",
        timeout_ms=2500.0,
        crash_at_ms=8000.0,
        observe_end_ms=13000.0,
    )
    assert res["false_positives"] == 0
    assert res["crash_detected"] is True
    assert res["detection_lag_ms"] is not None
    assert 2000.0 <= res["detection_lag_ms"] <= 3000.0


def test_simulate_phi_accrual_detects_crash_without_fp() -> None:
    res = simulate_failure_detector(
        _steady_trace(),
        detector="phi_accrual",
        phi_threshold=6.0,
        crash_at_ms=8000.0,
        observe_end_ms=13000.0,
    )
    assert res["false_positives"] == 0
    assert res["crash_detected"] is True
    assert res["max_phi"] >= 6.0


def test_simulate_jitter_causes_false_positive_with_tight_timeout() -> None:
    jittery = [0.0, 1000.0, 3500.0, 4500.0, 5500.0]
    res = simulate_failure_detector(jittery, detector="fixed_timeout", timeout_ms=1800.0, observe_end_ms=6000.0)
    assert res["false_positives"] >= 1


def test_compare_heartbeat_detectors_returns_four() -> None:
    res = compare_heartbeat_detectors(_steady_trace(), crash_at_ms=8000.0, observe_end_ms=15000.0)
    assert len(res["comparisons"]) == 4
    assert isinstance(res["recommended_config"], str)


def test_tune_heartbeat_lease_values() -> None:
    res = tune_heartbeat_lease(expected_interval_ms=1000, p99_jitter_ms=300, allowed_missed_beats=3, clock_skew_ms=100)
    assert res["recommended_timeout_ms"] == 3550
    assert res["recommended_lease_ttl_ms"] > res["recommended_timeout_ms"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        compute_phi_score([1000.0], elapsed_ms=1000.0)
    with pytest.raises(ValueError):
        simulate_failure_detector([0.0, 1000.0], detector="phi_accrual")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("tune_heartbeat_lease", {"expected_interval_ms": 500})
    assert out["recommended_lease_ttl_ms"] > 500

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
