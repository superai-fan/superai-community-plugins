"""Unit tests for prompt-ab-router plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    assign_variant,
    audit_bucket_split,
    handle_tool_call,
    simulate_bandit,
    ucb1_select,
)
from src.prompt_ab_router import main


def _variants() -> list[dict]:
    return [{"id": "control", "weight": 50}, {"id": "candidate", "weight": 50}]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-prompt-ab-router"
    assert {t["name"] for t in TOOL_SPEC} == {
        "assign_variant",
        "audit_bucket_split",
        "ucb1_select",
        "simulate_bandit",
    }


def test_assign_variant_is_deterministic_sticky():
    r1 = assign_variant("user_123", _variants(), experiment_salt="exp_v1")
    r2 = assign_variant("user_123", _variants(), experiment_salt="exp_v1")
    assert r1["assigned_variant"] == r2["assigned_variant"]
    assert r1["bucket"] == r2["bucket"]


def test_audit_bucket_split_balanced():
    ids = [f"u_{i}" for i in range(400)]
    res = audit_bucket_split(ids, _variants(), experiment_salt="balance_test")
    assert res["srm_detected"] is False
    assert abs(res["breakdown"][0]["observed_ratio"] - 0.5) < 0.08


def test_ucb1_select_prefers_unpulled_and_high_bound():
    cold = ucb1_select([{"id": "a", "pulls": 10, "total_reward": 8}, {"id": "b", "pulls": 0, "total_reward": 0}])
    assert cold["selected_arm"] == "b"

    warm = ucb1_select([{"id": "a", "pulls": 50, "total_reward": 45}, {"id": "b", "pulls": 50, "total_reward": 10}])
    assert warm["selected_arm"] == "a"


def test_simulate_bandit_thompson_and_ucb1():
    rates = {"v1": 0.2, "v2": 0.8, "v3": 0.4}
    th = simulate_bandit(rates, rounds=400, strategy="thompson", seed=7)
    assert th["most_pulled_variant"] == "v2"
    uc = simulate_bandit(rates, rounds=400, strategy="ucb1", seed=7)
    assert uc["most_pulled_variant"] == "v2"


def test_validation_errors():
    with pytest.raises(ValueError, match="positive"):
        assign_variant("u1", [{"id": "a", "weight": 0}])
    with pytest.raises(ValueError, match="at least 2"):
        simulate_bandit({"only": 0.5})
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_dispatch():
    res = handle_tool_call("assign_variant", {"entity_id": "abc", "variants": _variants()})
    assert res["assigned_variant"] in {"control", "candidate"}


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"true_rates": {"a": 0.1, "b": 0.9}, "rounds": 100})
    assert main(["--tool", "simulate_bandit", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["best_true_variant"] == "b"
