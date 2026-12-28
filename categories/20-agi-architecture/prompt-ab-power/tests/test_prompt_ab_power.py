"""Unit tests for prompt-ab-power."""

from __future__ import annotations

import pytest

from src.prompt_ab_power import (
    PLUGIN_ID,
    TOOL_SPEC,
    calc_mde,
    calc_power,
    calc_sample_size,
    compare_paired_results,
    handle_tool_call,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-prompt-ab-power"
    assert len(TOOL_SPEC) == 4


def test_calc_sample_size_reasonable() -> None:
    res = calc_sample_size(0.70, 0.78, alpha=0.05, power=0.80, two_sided=True)
    assert 400 <= res["n_per_variant"] <= 550
    assert res["total_samples"] == res["n_per_variant"] * 2


def test_calc_power_matches_sample_size() -> None:
    ss = calc_sample_size(0.50, 0.60, alpha=0.05, power=0.80)
    pw = calc_power(0.50, 0.60, ss["n_per_variant"], alpha=0.05)
    assert pw["achieved_power"] >= 0.80
    assert pw["underpowered"] is False


def test_calc_mde_shrinks_with_larger_n() -> None:
    m_small = calc_mde(0.5, 100)
    m_large = calc_mde(0.5, 1000)
    assert m_small["reachable"] is True and m_large["reachable"] is True
    assert m_large["mde_absolute"] < m_small["mde_absolute"]


def test_compare_paired_results_significant() -> None:
    res = compare_paired_results(a_only_pass=5, b_only_pass=28, both_pass=60, both_fail=7, alpha=0.05)
    assert res["significant"] is True
    assert res["winner"] == "variant_b"
    assert res["diff_ci"][0] > 0.0


def test_compare_paired_results_tie() -> None:
    res = compare_paired_results(a_only_pass=0, b_only_pass=0, both_pass=10, both_fail=5)
    assert res["significant"] is False
    assert res["winner"] == "inconclusive"
    assert res["p_value"] == 1.0


def test_invalid_rates_raise() -> None:
    with pytest.raises(ValueError, match="strictly between 0 and 1"):
        calc_sample_size(0.0, 0.2)
    with pytest.raises(ValueError, match="must differ"):
        calc_sample_size(0.5, 0.5)


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("calc_sample_size", {"baseline_rate": 0.6, "target_rate": 0.7})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["n_per_variant"] > 0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
