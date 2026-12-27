"""Tests for superai-bipartite-match."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-bipartite-match"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/bipartite-match")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_hopcroft_karp_perfect_matching() -> None:
    edges = [["u1", "v1"], ["u1", "v2"], ["u2", "v1"], ["u3", "v2"], ["u3", "v3"]]
    res = handle_tool("hopcroft_karp", {"edges": edges})
    assert res["ok"] is True
    data = res["result"]
    assert data["matching_size"] == 3
    assert data["is_perfect"] is True


def test_hopcroft_karp_incomplete() -> None:
    edges = [["a", "x"], ["b", "x"], ["c", "x"], ["c", "y"]]
    res = handle_tool("hopcroft_karp", {"edges": edges})
    assert res["ok"] is True
    assert res["result"]["matching_size"] == 2
    assert res["result"]["is_perfect"] is False
    assert len(res["result"]["unmatched_left"]) == 1


def test_min_vertex_cover_konig_verified() -> None:
    edges = [["a", "x"], ["b", "x"], ["c", "x"], ["c", "y"], ["d", "y"]]
    res = handle_tool("min_vertex_cover", {"edges": edges})
    assert res["ok"] is True
    data = res["result"]
    assert data["konig_verified"] is True
    assert data["cover_size"] == data["matching_size"] == 2
    assert data["independent_set_size"] == 4


def test_dulmage_mendelsohn_three_blocks() -> None:
    # Over-constrained: u1, u2 -> v1; Well: u3 -> v2; Under: u4 -> v3, v4
    edges = [["u1", "v1"], ["u2", "v1"], ["u3", "v2"], ["u4", "v3"], ["u4", "v4"]]
    res = handle_tool("dulmage_mendelsohn", {"edges": edges})
    assert res["ok"] is True
    data = res["result"]
    assert data["over_constrained"]["right"] == ["v1"]
    assert data["well_constrained"] == {"left": ["u3"], "right": ["v2"]}
    assert data["under_constrained"]["left"] == ["u4"]


def test_hall_check_satisfied_and_violated() -> None:
    ok = handle_tool("hall_check", {"edges": [["u1", "v1"], ["u2", "v2"], ["u1", "v2"]]})
    assert ok["result"]["hall_satisfied"] is True
    assert ok["result"]["deficit"] == 0

    bad = handle_tool("hall_check", {"edges": [["u1", "v1"], ["u2", "v1"], ["u3", "v1"]]})
    assert bad["result"]["hall_satisfied"] is False
    assert bad["result"]["verified_violation"] is True
    assert bad["result"]["deficit"] == 2


def test_empty_edges_isolated_nodes() -> None:
    res = handle_tool("hopcroft_karp", {"left": ["a", "b"], "right": ["x"], "edges": []})
    assert res["ok"] is True
    assert res["result"]["matching_size"] == 0
    assert res["result"]["unmatched_left"] == ["a", "b"]


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("hopcroft_karp", {"edges": [["only_one"]]})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "hopcroft_karp", "--args", '{"edges":[["a","1"],["b","2"]]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["matching_size"] == 2
    assert main(["--tool", "hall_check", "--args", "{bad"]) == 1
