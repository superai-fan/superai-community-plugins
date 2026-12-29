"""Tests for reservoir-sample plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import reservoir_sample as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-reservoir-sample"
    assert manifest["slug"] == "reservoir-sample"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_algorithm_r_deterministic() -> None:
    items = list(range(100))
    r1 = mod.algorithm_r(items, k=12, seed=7)
    r2 = mod.algorithm_r(items, k=12, seed=7)
    assert r1["sample_count"] == 12
    assert r1["sample"] == r2["sample"]
    assert len(set(r1["sample"])) == 12


def test_weighted_ares_favors_heavy() -> None:
    items = [{"item": f"heavy-{i}", "weight": 100.0} for i in range(5)] + [{"item": f"light-{i}", "weight": 0.1} for i in range(25)]
    res = mod.weighted_ares(items, k=5, seed=11)
    assert res["sample_count"] == 5
    heavy_picked = sum(1 for x in res["sample"] if x.startswith("heavy-"))
    assert heavy_picked >= 4


def test_stratified_sample_proportional_and_equal() -> None:
    items = [{"id": i, "grp": "major"} for i in range(18)] + [{"id": 18 + i, "grp": "minor"} for i in range(6)]
    prop = mod.stratified_sample(items, "grp", k=8, allocation="proportional", seed=5)
    assert prop["strata"]["major"]["sampled"] == 6
    assert prop["strata"]["minor"]["sampled"] == 2

    eq = mod.stratified_sample(items, "grp", k=8, allocation="equal", seed=5)
    assert eq["strata"]["major"]["sampled"] == 4
    assert eq["strata"]["minor"]["sampled"] == 4


def test_frequency_summary() -> None:
    res = mod.frequency_summary(["a", "a", "b", "b"], top_k=2)
    assert res["unique_values"] == 2
    assert res["entropy_bits"] == 1.0


def test_check_drift_numeric_and_categorical() -> None:
    same_num = mod.check_drift(list(range(20)), list(range(20)), threshold=0.2)
    assert same_num["drift_detected"] is False

    shifted = mod.check_drift(list(range(20)), [x + 100 for x in range(20)], threshold=0.2)
    assert shifted["drift_detected"] is True
    assert shifted["statistic"] == 1.0

    cat_drift = mod.check_drift(["a"] * 10, ["b"] * 10, mode="categorical", threshold=0.2)
    assert cat_drift["drift_detected"] is True


def test_validation_errors() -> None:
    assert mod.handle_tool("algorithm_r", {"items": [1, 2], "k": 0})["ok"] is False
    assert mod.handle_tool("weighted_ares", {"items": [{"item": "x", "weight": -1}], "k": 1})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"items": [1, 2, 3, 4, 5], "k": 2, "seed": 42}
    assert mod.main(["--tool", "algorithm_r", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["sample_count"] == 2
