"""Unit tests for eval-human-kappa."""

from __future__ import annotations

import pytest

from src.eval_human_kappa import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_confusion_matrix,
    compute_fleiss_kappa,
    handle_tool_call,
    pairwise_cohen_kappa,
    triage_disagreements,
)


ITEMS = [
    {"id": "q1", "topic": "safety", "ratings": {"r1": "pass", "r2": "pass", "r3": "pass"}},
    {"id": "q2", "topic": "safety", "ratings": {"r1": "fail", "r2": "fail", "r3": "fail"}},
    {"id": "q3", "topic": "style", "ratings": {"r1": "pass", "r2": "pass", "r3": "warn"}},
    {"id": "q4", "topic": "logic", "ratings": {"r1": "pass", "r2": "fail", "r3": "warn"}},
    {"id": "q5", "topic": "logic", "ratings": {"r1": "fail", "r2": "fail", "r3": "fail"}},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-eval-human-kappa"
    assert len(TOOL_SPEC) == 4


def test_pairwise_cohen_kappa_values() -> None:
    res = pairwise_cohen_kappa(ITEMS)
    assert res["rater_count"] == 3
    assert len(res["pairs"]) == 3
    assert res["mean_cohen_kappa"] is not None
    r1_r2 = next(p for p in res["pairs"] if p["rater_a"] == "r1" and p["rater_b"] == "r2")
    assert r1_r2["percent_agreement"] == 0.8


def test_compute_fleiss_kappa_perfect() -> None:
    perfect = [
        {"id": "a", "ratings": {"r1": "yes", "r2": "yes", "r3": "yes"}},
        {"id": "b", "ratings": {"r1": "no", "r2": "no", "r3": "no"}},
    ]
    res = compute_fleiss_kappa(perfect)
    assert res["fleiss_kappa"] == 1.0
    assert res["agreement_band"] == "almost_perfect"


def test_compute_fleiss_kappa_mixed() -> None:
    res = compute_fleiss_kappa(ITEMS)
    assert res["item_count"] == 5
    assert res["raters_per_item"] == 3
    assert -1.0 <= res["fleiss_kappa"] <= 1.0


def test_build_confusion_matrix() -> None:
    res = build_confusion_matrix(ITEMS, "r1", "r2")
    assert res["shared_items"] == 5
    assert res["disagreement_count"] == 1
    assert res["matrix"]["pass"]["fail"] == 1
    assert res["matrix"]["fail"]["fail"] == 2


def test_triage_disagreements_orders_by_entropy() -> None:
    res = triage_disagreements(ITEMS, min_majority_ratio=0.66)
    assert res["items"][0]["id"] == "q4"
    assert res["items"][0]["status"] == "needs_adjudication"
    assert res["golden_ready_count"] == 4
    assert res["needs_adjudication_count"] == 1


def test_fleiss_unbalanced_raters_raises() -> None:
    unbalanced = [
        {"id": "a", "ratings": {"r1": "yes", "r2": "yes"}},
        {"id": "b", "ratings": {"r1": "no", "r2": "no", "r3": "no"}},
    ]
    with pytest.raises(ValueError, match="same number"):
        compute_fleiss_kappa(unbalanced)


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("compute_fleiss_kappa", {"items": ITEMS})
    assert res["plugin_id"] == PLUGIN_ID
    assert "fleiss_kappa" in res
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
