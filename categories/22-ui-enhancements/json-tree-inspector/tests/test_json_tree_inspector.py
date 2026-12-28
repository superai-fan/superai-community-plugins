"""Unit tests for superai-json-tree-inspector."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_json_trees,
    handle_tool_call,
    infer_json_schema,
    parse_structured_input,
    query_jsonpath,
    render_tree_html,
)
from src.json_tree_inspector import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-json-tree-inspector"
    names = [tool["name"] for tool in TOOL_SPEC]
    assert names == [
        "infer_json_schema",
        "query_jsonpath",
        "diff_json_trees",
        "render_tree_html",
    ]


def test_parse_simple_yaml() -> None:
    yaml_text = """
    # sample config
    name: "demo"
    enabled: true
    retries: 3
    tags:
      - ui
      - schema
    nested:
      mode: strict
      ratio: 0.75
    """
    parsed = parse_structured_input(yaml_text)
    assert parsed == {
        "name": "demo",
        "enabled": True,
        "retries": 3,
        "tags": ["ui", "schema"],
        "nested": {"mode": "strict", "ratio": 0.75},
    }


def test_infer_json_schema_formats_and_cardinality() -> None:
    payload = {
        "id": "550e8400-e29b-41d4-a716-446655440000",
        "email": "ada@example.org",
        "created_at": "2026-12-26",
        "items": [
            {"sku": "A1", "price": 10},
            {"sku": "B2", "price": 25.5, "note": "sale"},
        ],
    }
    res = infer_json_schema(payload)
    props = res["schema"]["properties"]
    assert props["id"]["format"] == "uuid"
    assert props["email"]["format"] == "email"
    assert props["created_at"]["format"] == "date"
    item_schema = props["items"]["items"]
    assert item_schema["type"] == "object"
    assert item_schema["required"] == ["sku", "price"]
    assert item_schema["properties"]["price"]["type"] == "number"
    assert res["stats"]["max_array_length"] == 2


def test_query_jsonpath_dot_slice_and_recursive() -> None:
    payload = {
        "store": {
            "books": [
                {"title": "One", "price": 8},
                {"title": "Two", "price": 15},
                {"title": "Three", "price": 22},
            ],
            "meta": {"title": "Catalog"},
        }
    }
    assert query_jsonpath(payload, "$.store.books[0:2].title")["values"] == ["One", "Two"]
    assert query_jsonpath(payload, "$.store.books[-1].price")["values"] == [22]
    assert query_jsonpath(payload, "$..title")["values"] == ["One", "Two", "Three", "Catalog"]


def test_query_jsonpath_filter_and_union() -> None:
    payload = {
        "items": [
            {"name": "alpha", "score": 90, "tags": ["fast"]},
            {"name": "beta", "score": 40, "tags": ["slow"]},
            {"name": "gamma", "score": 75, "tags": ["fast", "ui"]},
        ]
    }
    filtered = query_jsonpath(payload, "$.items[?(@.score >= 75)].name")
    assert filtered["values"] == ["alpha", "gamma"]
    contains = query_jsonpath(payload, "$.items[?(@.tags contains 'ui')].name")
    assert contains["values"] == ["gamma"]
    union = query_jsonpath(payload, "$.items[0,2].name")
    assert union["values"] == ["alpha", "gamma"]


def test_query_jsonpath_errors() -> None:
    with pytest.raises(ValueError, match="start with"):
        query_jsonpath({"a": 1}, "a.b")
    with pytest.raises(ValueError, match="Unclosed"):
        query_jsonpath({"a": [1]}, "$.a[0")
    with pytest.raises(ValueError, match="Unsupported filter"):
        query_jsonpath({"a": [{"x": 1}]}, "$.a[?(1 == 1)]")


def test_diff_json_trees_changes_and_ignore_options() -> None:
    left = {"a": 1, "b": "old", "c": [1, 2], "drop": True, "ts": 100}
    right = {"a": 1, "b": "new", "c": [2, 1], "add": "ok", "ts": 200}
    res = diff_json_trees(left, right, ignore_list_order=True, ignore_paths=["$.ts"])
    assert not res["identical"]
    assert res["summary"] == {"added": 1, "removed": 1, "modified": 1, "type_changed": 0}
    res_type = diff_json_trees({"v": 1}, {"v": "1"})
    assert res_type["summary"]["type_changed"] == 1


def test_render_tree_html_zero_cdn_and_xss_escaped() -> None:
    res = render_tree_html({"msg": "<script>alert(1)</script>", "arr": [1, 2]}, title="<b>Demo</b>")
    markup = res["html"]
    assert "<script>alert(1)</script>" not in markup
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in markup
    assert "<svg " in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("query_jsonpath", {"data": '{"k": 42}', "expression": "$.k"})
    assert res["values"] == [42]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Missing required"):
        handle_tool_call("infer_json_schema", {})


def test_cli_list_tools_and_invoke(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "diff_json_trees", "--args", '{"left":{"a":1},"right":{"a":1}}']) == 0
    diffed = json.loads(capsys.readouterr().out)
    assert diffed["identical"] is True
