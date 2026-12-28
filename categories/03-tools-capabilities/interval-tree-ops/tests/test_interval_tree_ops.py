"""Tests for superai-interval-tree-ops."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-interval-tree-ops"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/interval-tree-ops")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_merge_intervals_adjacent_toggle() -> None:
    ivs = [[1, 3], [3, 5], [7, 10], [8, 12]]
    r_adj = handle_tool("merge_intervals", {"intervals": ivs, "merge_adjacent": True})
    assert r_adj["ok"] is True
    assert r_adj["result"]["merged"] == [[1, 5], [7, 12]]
    assert r_adj["result"]["total_coverage"] == pytest.approx(9.0)

    r_sep = handle_tool("merge_intervals", {"intervals": ivs, "merge_adjacent": False})
    assert r_sep["result"]["merged"] == [[1, 3], [3, 5], [7, 12]]


def test_intersect_intervals() -> None:
    a = [[0, 4], [6, 10], [12, 15]]
    b = [[2, 7], [9, 14]]
    res = handle_tool("intersect_intervals", {"set_a": a, "set_b": b})
    assert res["ok"] is True
    assert res["result"]["intersection"] == [[2, 4], [6, 7], [9, 10], [12, 14]]
    assert res["result"]["total_overlap"] == pytest.approx(6.0)


def test_subtract_and_complement() -> None:
    diff = handle_tool("subtract_intervals", {"set_a": [[0, 10]], "set_b": [[2, 4], [6, 8]]})
    assert diff["ok"] is True
    assert diff["result"]["difference"] == [[0, 2], [4, 6], [8, 10]]
    assert diff["result"]["remaining_length"] == pytest.approx(6.0)

    comp = handle_tool("subtract_intervals", {"domain": [9, 17], "set_b": [[8, 10], [12, 14]]})
    assert comp["ok"] is True
    assert comp["result"]["difference"] == [[10, 12], [14, 17]]


def test_peak_concurrency_half_open() -> None:
    ivs = [[0, 5], [2, 7], [4, 6], [5, 8], [10, 12]]
    res = handle_tool("peak_concurrency", {"intervals": ivs})
    assert res["ok"] is True
    data = res["result"]
    assert data["peak"] == 3
    assert data["peak_windows"] == [[4, 5], [5, 6]]
    assert data["total_peak_duration"] == pytest.approx(2.0)
    assert data["total_area"] == pytest.approx(17.0)


def test_find_gaps_with_min_filter() -> None:
    busy = [[9, 10], [10.5, 12], [13, 15], [16, 17]]
    res = handle_tool("find_gaps", {"intervals": busy, "window_start": 9, "window_end": 18, "min_gap": 1})
    assert res["ok"] is True
    data = res["result"]
    assert data["gaps"] == [[12, 13], [15, 16], [17, 18]]
    assert data["longest_gap"] == pytest.approx(1.0)
    assert data["gap_count"] == 3


def test_dict_input_and_empty_cases() -> None:
    ivs = [{"start": 1, "end": 4}, {"start": 2, "end": 6}]
    res = handle_tool("merge_intervals", {"intervals": ivs})
    assert res["ok"] is True
    assert res["result"]["merged"] == [[1, 6]]

    empty = handle_tool("peak_concurrency", {"intervals": []})
    assert empty["ok"] is True
    assert empty["result"]["peak"] == 0


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("merge_intervals", {"intervals": [[5, 2]]})["ok"] is False
    assert handle_tool("subtract_intervals", {"set_b": [[1, 2]]})["ok"] is False
    assert handle_tool("find_gaps", {"intervals": [], "window_start": 5, "window_end": 2})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "merge_intervals", "--args", '{"intervals":[[1,4],[3,6]]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["merged"] == [[1, 6]]
    assert main(["--tool", "merge_intervals", "--args", "{bad"]) == 1
