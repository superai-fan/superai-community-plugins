"""Tests for superai-simplex-transport."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent

CLASSIC = {
    "supply": [20, 30, 25],
    "demand": [15, 25, 35],
    "costs": [[8, 6, 10], [9, 12, 13], [14, 9, 16]],
}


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
    assert manifest["id"] == PLUGIN_ID == "superai-simplex-transport"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/simplex-transport")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_solve_transport_all_methods_same_optimum() -> None:
    totals = []
    for method in ("northwest", "least_cost", "vam"):
        res = handle_tool("solve_transport", {**CLASSIC, "method": method})
        assert res["ok"] is True
        assert res["result"]["optimal"] is True
        totals.append(res["result"]["total_cost"])
    assert totals[0] == pytest.approx(totals[1])
    assert totals[1] == pytest.approx(totals[2])
    assert totals[0] == pytest.approx(755.0)


def test_compare_initializers_vam_beats_nw() -> None:
    res = handle_tool("compare_initializers", CLASSIC)
    assert res["ok"] is True
    comp = res["result"]["comparison"]
    assert comp["vam"]["initial_cost"] <= comp["northwest"]["initial_cost"]
    assert res["result"]["optimal_cost"] == pytest.approx(755.0)


def test_unbalanced_supply_excess_and_shortage() -> None:
    excess = handle_tool("balance_problem", {"supply": [30, 30], "demand": [20, 25], "costs": [[1, 2], [3, 4]]})
    assert excess["ok"] is True
    assert excess["result"]["balanced_with"] == "dummy_demand"
    assert excess["result"]["dummy_amount"] == pytest.approx(15.0)

    short = handle_tool("solve_transport", {"supply": [10, 10], "demand": [15, 15], "costs": [[2, 5], [4, 1]]})
    assert short["ok"] is True
    assert short["result"]["balanced_with"] == "dummy_supply"
    assert short["result"]["total_cost"] == pytest.approx(30.0)


def test_evaluate_plan_feasible_and_infeasible() -> None:
    good = handle_tool(
        "evaluate_plan",
        {"supply": [10, 20], "demand": [15, 15], "costs": [[2, 3], [4, 1]], "shipments": [[10, 0], [5, 15]]},
    )
    assert good["ok"] is True
    assert good["result"]["exact_match"] is True
    assert good["result"]["total_cost"] == pytest.approx(55.0)

    bad = handle_tool(
        "evaluate_plan",
        {"supply": [10, 20], "demand": [15, 15], "costs": [[2, 3], [4, 1]], "shipments": [[12, 0], [5, 15]]},
    )
    assert bad["result"]["feasible_le"] is False


def test_degenerate_case() -> None:
    res = handle_tool("solve_transport", {"supply": [10, 10], "demand": [10, 10], "costs": [[5, 2], [3, 4]]})
    assert res["ok"] is True
    assert res["result"]["optimal"] is True
    assert res["result"]["total_cost"] == pytest.approx(50.0)


def test_single_source_single_sink() -> None:
    res = handle_tool("solve_transport", {"supply": [42], "demand": [42], "costs": [[7]]})
    assert res["ok"] is True
    assert res["result"]["total_cost"] == pytest.approx(294.0)


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("solve_transport", {"supply": [10], "demand": [10], "costs": [[1, 2]]})["ok"] is False
    assert handle_tool("solve_transport", {**CLASSIC, "method": "invalid"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "balance_problem", "--args", json.dumps(CLASSIC)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["is_balanced"] is True
    assert main(["--tool", "solve_transport", "--args", "{bad"]) == 1
