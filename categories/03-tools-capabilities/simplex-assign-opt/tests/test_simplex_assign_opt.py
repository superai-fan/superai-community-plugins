"""Tests for superai-simplex-assign-opt."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-simplex-assign-opt"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/simplex-assign-opt")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_hungarian_minimize_square() -> None:
    mat = [[9, 2, 7], [6, 4, 3], [5, 8, 1]]
    res = handle_tool("hungarian_assign", {"matrix": mat, "objective": "minimize"})
    assert res["ok"] is True
    data = res["result"]
    assert data["assigned_count"] == 3
    # Best: (0,1)=2 + (1,0)=6 + (2,2)=1 = 9
    assert data["total_cost"] == pytest.approx(9.0)


def test_hungarian_maximize_and_rectangular() -> None:
    mat = [[10, 19, 8, 15], [10, 18, 7, 17], [13, 16, 9, 14]]
    res = handle_tool(
        "hungarian_assign",
        {"matrix": mat, "objective": "maximize", "row_labels": ["W1", "W2", "W3"]},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["assigned_count"] == 3
    # Best: W1->1 (19) + W2->3 (17) + W3->0 (13) = 49
    assert data["total_value"] == pytest.approx(49.0)


def test_hungarian_tall_rectangular() -> None:
    mat = [[5, 1], [2, 8], [7, 3]]
    res = handle_tool("hungarian_assign", {"matrix": mat, "objective": "minimize"})
    assert res["ok"] is True
    assert res["result"]["assigned_count"] == 2
    assert res["result"]["total_cost"] == pytest.approx(3.0)


def test_bottleneck_assign() -> None:
    mat = [[1, 100, 100], [100, 4, 5], [100, 6, 3]]
    res = handle_tool("bottleneck_assign", {"matrix": mat})
    assert res["ok"] is True
    data = res["result"]
    assert data["assigned_count"] == 3
    assert data["bottleneck_cost"] == pytest.approx(4.0)


def test_stable_matching_gale_shapley() -> None:
    proposers = {"A": ["X", "Y", "Z"], "B": ["Y", "X", "Z"], "C": ["X", "Y", "Z"]}
    receivers = {"X": ["B", "A", "C"], "Y": ["A", "B", "C"], "Z": ["A", "B", "C"]}
    res = handle_tool("stable_matching", {"proposers": proposers, "receivers": receivers})
    assert res["ok"] is True
    data = res["result"]
    assert data["pair_count"] == 3
    assert data["is_stable"] is True
    assert data["matching"] == {"A": "X", "B": "Y", "C": "Z"}
    assert data["avg_proposer_rank"] == pytest.approx(5.0 / 3.0, abs=1e-4)


def test_verify_stability_detects_blocking_pair() -> None:
    proposers = {"A": ["X", "Y"], "B": ["X", "Y"]}
    receivers = {"X": ["A", "B"], "Y": ["A", "B"]}
    bad = handle_tool("verify_stability", {"proposers": proposers, "receivers": receivers, "matching": {"A": "Y", "B": "X"}})
    assert bad["ok"] is True
    assert bad["result"]["is_stable"] is False
    assert {"proposer": "A", "receiver": "X"} in bad["result"]["blocking_pairs"]

    good = handle_tool("verify_stability", {"proposers": proposers, "receivers": receivers, "matching": {"A": "X", "B": "Y"}})
    assert good["result"]["is_stable"] is True


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("hungarian_assign", {"matrix": []})["ok"] is False
    assert handle_tool("hungarian_assign", {"matrix": [[1]], "objective": "bad"})["ok"] is False
    assert handle_tool("verify_stability", {"proposers": {"A": ["X"]}, "receivers": {"X": ["A"]}, "matching": {"A": "Z"}})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "hungarian_assign", "--args", '{"matrix":[[4,1],[2,3]]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_cost"] == pytest.approx(3.0)
    assert main(["--tool", "hungarian_assign", "--args", "{bad"]) == 1
