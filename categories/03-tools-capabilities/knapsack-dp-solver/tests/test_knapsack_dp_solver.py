"""Tests for superai-knapsack-dp-solver."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-knapsack-dp-solver"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/knapsack-dp-solver")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_knapsack_01_classic() -> None:
    items = [
        {"name": "a", "weight": 1, "value": 1},
        {"name": "b", "weight": 3, "value": 4},
        {"name": "c", "weight": 4, "value": 5},
        {"name": "d", "weight": 5, "value": 7},
    ]
    res = handle_tool("solve_knapsack_01", {"capacity": 7, "items": items})
    assert res["ok"] is True
    data = res["result"]
    assert data["max_value"] == pytest.approx(9.0)
    assert data["total_weight"] == 7
    assert {it["name"] for it in data["chosen_items"]} == {"b", "c"}


def test_knapsack_bounded_binary_split() -> None:
    items = [
        {"name": "gem", "weight": 2, "value": 6, "count": 2},
        {"name": "bar", "weight": 3, "value": 10, "count": 1},
        {"name": "coin", "weight": 1, "value": 2, "count": 5},
    ]
    res = handle_tool("solve_knapsack_bounded", {"capacity": 7, "items": items, "mode": "bounded"})
    assert res["ok"] is True
    data = res["result"]
    # Best: 1 bar (3,10) + 2 gems (4,12) = weight 7, value 22
    assert data["max_value"] == pytest.approx(22.0)
    assert data["total_weight"] == 7


def test_knapsack_unbounded() -> None:
    items = [
        {"name": "small", "weight": 2, "value": 5},
        {"name": "med", "weight": 3, "value": 8},
    ]
    res = handle_tool("solve_knapsack_bounded", {"capacity": 8, "items": items, "mode": "unbounded"})
    assert res["ok"] is True
    data = res["result"]
    # Best: 2 med (6,16) + 1 small (2,5) = weight 8, value 21
    assert data["max_value"] == pytest.approx(21.0)
    assert data["total_weight"] == 8


def test_subset_sum_exact_and_closest() -> None:
    exact = handle_tool("solve_subset_sum", {"numbers": [3, 34, 4, 12, 5, 2], "target": 9})
    assert exact["ok"] is True
    assert exact["result"]["exact_match"] is True
    assert sum(exact["result"]["subset_values"]) == 9

    miss = handle_tool("solve_subset_sum", {"numbers": [4, 7, 10], "target": 13})
    assert miss["ok"] is True
    assert miss["result"]["exact_match"] is False
    assert miss["result"]["closest_sum"] == 11
    assert miss["result"]["gap"] == 2


def test_coin_change_reachable_and_unreachable() -> None:
    res = handle_tool("solve_coin_change", {"coins": [1, 5, 10, 25], "amount": 63, "count_ways": True})
    assert res["ok"] is True
    data = res["result"]
    assert data["reachable"] is True
    assert data["min_coins"] == 6
    assert sum(int(k) * v for k, v in data["coin_counts"].items()) == 63
    assert data["total_combinations"] > 0

    nope = handle_tool("solve_coin_change", {"coins": [2, 4], "amount": 7})
    assert nope["ok"] is True
    assert nope["result"]["reachable"] is False
    assert nope["result"]["min_coins"] is None
    assert nope["result"]["total_combinations"] == 0


def test_fractional_knapsack_and_gap() -> None:
    items = [
        {"name": "gold", "weight": 10, "value": 60},
        {"name": "silver", "weight": 20, "value": 100},
        {"name": "bronze", "weight": 30, "value": 120},
    ]
    res = handle_tool("solve_fractional_knapsack", {"capacity": 50, "items": items, "compare_01": True})
    assert res["ok"] is True
    data = res["result"]
    assert data["max_value"] == pytest.approx(240.0)
    assert data["knapsack_01_value"] == pytest.approx(220.0)
    assert data["integrality_gap"] == pytest.approx(20.0)


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("bad_tool", {})["ok"] is False
    assert handle_tool("solve_knapsack_01", {"capacity": -1, "items": []})["ok"] is False
    assert handle_tool("solve_coin_change", {"coins": [0, 5], "amount": 10})["ok"] is False
    assert handle_tool("solve_knapsack_bounded", {"capacity": 5, "items": [], "mode": "weird"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "solve_coin_change", "--args", '{"coins":[1,3,4],"amount":6}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["min_coins"] == 2
    assert main(["--tool", "solve_coin_change", "--args", "{bad"]) == 1
