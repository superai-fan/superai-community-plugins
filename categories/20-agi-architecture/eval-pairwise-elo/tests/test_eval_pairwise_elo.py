"""Unit tests for eval-pairwise-elo."""

from __future__ import annotations

import pytest

from src.eval_pairwise_elo import (
    PLUGIN_ID,
    TOOL_SPEC,
    bootstrap_bt_ci,
    compute_online_elo,
    detect_match_upsets,
    fit_bradley_terry,
    handle_tool_call,
)


MATCHES = [
    {"id": "m1", "model_a": "alpha", "model_b": "beta", "winner": "a"},
    {"id": "m2", "model_a": "alpha", "model_b": "beta", "winner": "a"},
    {"id": "m3", "model_a": "alpha", "model_b": "beta", "winner": "a"},
    {"id": "m4", "model_a": "alpha", "model_b": "gamma", "winner": "a"},
    {"id": "m5", "model_a": "alpha", "model_b": "gamma", "winner": "a"},
    {"id": "m6", "model_a": "beta", "model_b": "gamma", "winner": "a"},
    {"id": "m7", "model_a": "alpha", "model_b": "gamma", "winner": "b"},  # upset
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-eval-pairwise-elo"
    assert len(TOOL_SPEC) == 4


def test_compute_online_elo_ordering() -> None:
    res = compute_online_elo(MATCHES, initial_rating=1200.0, k_factor=32.0)
    assert res["winner"] == "alpha"
    by_model = {r["model"]: r for r in res["leaderboard"]}
    assert by_model["alpha"]["elo"] > by_model["beta"]["elo"]
    assert by_model["alpha"]["elo"] > by_model["gamma"]["elo"]
    assert by_model["alpha"]["wins"] == 5 and by_model["alpha"]["losses"] == 1


def test_fit_bradley_terry_order_independent() -> None:
    r1 = fit_bradley_terry(MATCHES)
    r2 = fit_bradley_terry(list(reversed(MATCHES)))
    assert r1["winner"] == "alpha"
    m1 = {row["model"]: row["rating"] for row in r1["leaderboard"]}
    m2 = {row["model"]: row["rating"] for row in r2["leaderboard"]}
    for key in m1:
        assert abs(m1[key] - m2[key]) < 0.05


def test_bootstrap_bt_ci_deterministic() -> None:
    b1 = bootstrap_bt_ci(MATCHES, samples=40, seed=9)
    b2 = bootstrap_bt_ci(MATCHES, samples=40, seed=9)
    assert b1 == b2
    assert b1["models"][0]["ci_95"][0] <= b1["models"][0]["ci_95"][1]


def test_detect_match_upsets_finds_m7() -> None:
    res = detect_match_upsets(MATCHES, min_expected_prob=0.60)
    assert res["upset_count"] >= 1
    assert any(u["id"] == "m7" and u["underdog"] == "gamma" for u in res["upsets"])


def test_ties_supported() -> None:
    res = compute_online_elo([{"model_a": "x", "model_b": "y", "winner": "tie"}])
    assert res["leaderboard"][0]["elo"] == 1200.0
    assert res["leaderboard"][0]["ties"] == 1


def test_invalid_match_raises() -> None:
    with pytest.raises(ValueError, match="distinct"):
        compute_online_elo([{"model_a": "x", "model_b": "x", "winner": "a"}])
    with pytest.raises(ValueError, match="invalid winner"):
        fit_bradley_terry([{"model_a": "x", "model_b": "y", "winner": "maybe"}])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("fit_bradley_terry", {"matches": MATCHES})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["winner"] == "alpha"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
