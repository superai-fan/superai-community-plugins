"""Unit tests for offline-conflict."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    merge_g_counter,
    merge_or_set,
    three_way_json_merge,
    verify_crdt_convergence,
)
from src.offline_conflict import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-offline-conflict"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "three_way_json_merge",
        "merge_g_counter",
        "merge_or_set",
        "verify_crdt_convergence",
    }


def test_three_way_json_merge_nested_no_conflict() -> None:
    base = {"theme": "light", "sync": {"interval": 30, "wifi_only": False}}
    local = {"theme": "dark", "sync": {"interval": 30, "wifi_only": False}}
    remote = {"theme": "light", "sync": {"interval": 60, "wifi_only": True}}
    res = three_way_json_merge(base, local, remote)
    assert res["has_conflicts"] is False
    assert res["merged"] == {"theme": "dark", "sync": {"interval": 60, "wifi_only": True}}


def test_three_way_json_merge_conflict_strategies() -> None:
    base = {"title": "v0"}
    local = {"title": "local"}
    remote = {"title": "remote"}
    marked = three_way_json_merge(base, local, remote, strategy="mark")
    assert marked["has_conflicts"] is True
    assert marked["merged"]["title"]["__conflict__"] is True

    lw = three_way_json_merge(base, local, remote, strategy="local_wins")
    assert lw["merged"]["title"] == "local"

    rw = three_way_json_merge(base, local, remote, strategy="remote_wins")
    assert rw["merged"]["title"] == "remote"


def test_merge_g_counter() -> None:
    res = merge_g_counter([{"a": 2, "b": 1}, {"a": 1, "b": 4, "c": 3}])
    assert res["state"] == {"a": 2, "b": 4, "c": 3}
    assert res["value"] == 9


def test_merge_or_set_add_wins_on_new_tag() -> None:
    r1 = {"adds": {"apple": ["t1"], "banana": ["t2"]}, "removes": ["t1"]}
    r2 = {"adds": {"apple": ["t3"]}, "removes": []}
    res = merge_or_set([r1, r2])
    assert res["elements"] == ["apple", "banana"]


def test_verify_crdt_convergence_all_types() -> None:
    gc = verify_crdt_convergence("g_counter", [{"a": 1}, {"a": 3, "b": 2}, {"b": 5}])
    assert gc["converged"] is True

    ors = verify_crdt_convergence(
        "or_set",
        [
            {"adds": {"x": ["t1"]}, "removes": []},
            {"adds": {"y": ["t2"]}, "removes": ["t1"]},
            {"adds": {"x": ["t3"]}, "removes": []},
        ],
    )
    assert ors["converged"] is True

    lww = verify_crdt_convergence(
        "lww_register",
        [
            {"value": "A", "ts": 10, "actor": "n1"},
            {"value": "B", "ts": 10, "actor": "n2"},
            {"value": "C", "ts": 5, "actor": "n3"},
        ],
    )
    assert lww["converged"] is True
    assert lww["merged_state"]["value"] == "B"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        merge_g_counter([{"a": -1}])
    with pytest.raises(ValueError, match="at least 2"):
        verify_crdt_convergence("g_counter", [{"a": 1}])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("merge_g_counter", {"replicas": [{"x": 1}, {"x": 2}]})
    assert res["value"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
