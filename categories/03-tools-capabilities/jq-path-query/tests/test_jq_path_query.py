"""Tests for jq-path-query plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import jq_path_query as mod

SAMPLE = {
    "org": "superai",
    "meta.version": "2.0",
    "items": [
        {"id": 1, "name": "alpha", "group": "core", "score": 92, "tags": ["fast", "py"]},
        {"id": 2, "name": "beta", "group": "core", "score": 68, "tags": ["web"]},
        {"id": 3, "name": "gamma", "group": "edge", "score": 85, "tags": ["fast"]},
        {"id": 4, "name": "delta", "group": "edge", "score": 85, "tags": ["py", "edge"]},
    ],
    "nested": {"a": {"id": 10}, "b": [{"id": 20}]},
}


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-jq-path-query"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_dot_quoted_bracket_and_slice_paths() -> None:
    assert mod.query_json(".org", data=SAMPLE, unwrap_single=True)["results"] == "superai"
    assert mod.query_json('."meta.version"', data=SAMPLE, unwrap_single=True)["results"] == "2.0"
    assert mod.query_json('.items[-1].name', data=SAMPLE, unwrap_single=True)["results"] == "delta"
    sliced = mod.query_json(".items[1:3] | map(.name)", data=SAMPLE, unwrap_single=True)["results"]
    assert sliced == ["beta", "gamma"]


def test_wildcard_and_recursive_descent() -> None:
    names = mod.query_json(".items[*].name", data=SAMPLE)["results"]
    assert names == ["alpha", "beta", "gamma", "delta"]
    ids = mod.query_json("..id", data=SAMPLE)["results"]
    assert ids == [1, 2, 3, 4, 10, 20]


def test_filter_predicates_and_select() -> None:
    high = mod.query_json('.items[?(.score >= 85 and .group == "edge")] | map(.name)', data=SAMPLE, unwrap_single=True)
    assert high["results"] == ["gamma", "delta"]
    tagged = mod.query_json('.items | select(.tags contains "py") | .name', data=SAMPLE)
    assert tagged["results"] == ["alpha", "delta"]
    prefixed = mod.query_json('.items | select(.name startswith "be" or exists(.missing)) | .id', data=SAMPLE)
    assert prefixed["results"] == [2]


def test_pipeline_aggregations_and_transformations() -> None:
    sorted_names = mod.query_json(".items | sort_by(.score) | map(.name)", data=SAMPLE, unwrap_single=True)["results"]
    assert sorted_names[0] == "beta" and sorted_names[-1] == "alpha"

    grouped = mod.query_json(".items | group_by(.group) | keys", data=SAMPLE, unwrap_single=True)["results"]
    assert grouped == ["core", "edge"]

    uniq_scores = mod.query_json(".items | map(.score) | unique | sort | reverse", data=SAMPLE, unwrap_single=True)["results"]
    assert uniq_scores == [92, 85, 68]

    flat_len = mod.query_json(".items | map(.tags) | flatten | unique | length", data=SAMPLE, unwrap_single=True)["results"]
    assert flat_len == 4

    total_score = mod.query_json(".items | map(.score) | add", data=SAMPLE, unwrap_single=True)["results"]
    assert total_score == 330


def test_run_pipeline_with_trace() -> None:
    res = mod.run_pipeline(
        stages=[".items", "select(.score > 80)", "map(.score)", "max"],
        json_text=json.dumps(SAMPLE),
        trace=True,
    )
    assert res["results"] == [92]
    assert len(res["trace"]) == 4
    assert res["trace"][1]["count"] == 3


def test_patch_json_path_immutable() -> None:
    original = {"cfg": {"retries": 2}, "tags": ["a"]}
    res = mod.patch_json_path(
        data=original,
        operations=[
            {"op": "set", "path": ".cfg.retries", "value": 5},
            {"op": "set", "path": ".cfg.nested.mode", "value": "strict"},
            {"op": "append", "path": ".tags", "value": "b"},
            {"op": "delete", "path": ".cfg.retries"},
        ],
    )
    assert original["cfg"]["retries"] == 2
    assert original["tags"] == ["a"]
    assert "retries" not in res["data"]["cfg"]
    assert res["data"]["cfg"]["nested"]["mode"] == "strict"
    assert res["data"]["tags"] == ["a", "b"]


def test_inspect_paths_and_validate_expression() -> None:
    inspected = mod.inspect_paths(data={"a": {"b": [1, True]}, "c": None})
    assert inspected["root_type"] == "object"
    assert inspected["max_depth"] == 3
    leaf_paths = {leaf["path"] for leaf in inspected["leaves"]}
    assert ".a.b[0]" in leaf_paths and ".c" in leaf_paths

    val = mod.validate_expression(".items | select(.score > 80) | .name")
    assert val["valid"] is True and val["stage_count"] == 3


def test_error_handling_and_handle_tool_envelope() -> None:
    assert mod.handle_tool("query_json", {"data": {}, "expression": ".a[0:2:0]"})["ok"] is False
    assert mod.handle_tool("query_json", {"json_text": "{bad", "expression": "."})["ok"] is False
    assert mod.handle_tool("patch_json_path", {"data": {}, "operations": [{"op": "delete", "path": ".nope"}]})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False

    ok = mod.handle_tool("validate_expression", {"expression": ".items[*].id"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "validate_expression"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"data": {"nums": [3, 1, 2]}, "expression": ".nums | sort"})
    assert mod.main(["--tool", "query_json", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["results"] == [[1, 2, 3]]
