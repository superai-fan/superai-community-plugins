"""Unit tests for offline-sync-diff."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_json_patch,
    canonical_snapshot_hash,
    compute_json_patch,
    handle_tool_call,
    main,
    reconcile_three_way,
)


def test_compute_and_apply_json_patch_roundtrip() -> None:
    client = {"name": "doc", "tags": ["a", "b"], "meta": {"v": 1, "old": True}}
    server = {"name": "doc-v2", "tags": ["a", "b", "c"], "meta": {"v": 2}}
    diff = compute_json_patch(client, server)
    assert diff["plugin_id"] == PLUGIN_ID
    assert diff["in_sync"] is False
    assert diff["op_counts"]["add"] == 1
    assert diff["op_counts"]["replace"] == 2
    assert diff["op_counts"]["remove"] == 1

    applied = apply_json_patch(client, diff["patch"], expected_post_hash=diff["post_hash"])
    assert applied["hash_verified"] is True
    assert applied["result"] == server
    assert client["name"] == "doc"


def test_json_pointer_escaping_for_slashes_and_tildes() -> None:
    src = {"a/b": 1, "m~n": 2}
    dst = {"a/b": 10, "m~n": 20}
    diff = compute_json_patch(src, dst)
    paths = [op["path"] for op in diff["patch"]]
    assert "/a~1b" in paths
    assert "/m~0n" in paths
    assert apply_json_patch(src, diff["patch"])["result"] == dst


def test_compute_json_patch_ignore_paths() -> None:
    src = {"id": 1, "updated_at": "t1", "title": "old"}
    dst = {"id": 1, "updated_at": "t2", "title": "new"}
    diff = compute_json_patch(src, dst, ignore_paths=["/updated_at"])
    assert diff["op_count"] == 1
    assert diff["patch"][0]["path"] == "/title"


def test_apply_json_patch_detects_hash_mismatch() -> None:
    res = apply_json_patch({"a": 1}, [{"op": "replace", "path": "/a", "value": 2}], expected_post_hash="deadbeef")
    assert res["hash_verified"] is False


def test_reconcile_three_way_clean_merge() -> None:
    base = {"a": 1, "b": 2, "c": 3}
    client = {"a": 10, "b": 2, "c": 3}
    server = {"a": 1, "b": 20, "c": 3}
    res = reconcile_three_way(base, client, server)
    assert res["clean_merge"] is True
    assert res["merged_snapshot"] == {"a": 10, "b": 20, "c": 3}
    assert len(res["client_patch"]) == 1
    assert len(res["server_patch"]) == 1


def test_reconcile_three_way_conflict_strategies() -> None:
    base = {"title": "v0", "status": "draft"}
    client = {"title": "client-title", "status": "draft"}
    server = {"title": "server-title", "status": "draft"}
    cw = reconcile_three_way(base, client, server, conflict_strategy="client_wins")
    sw = reconcile_three_way(base, client, server, conflict_strategy="server_wins")
    assert cw["clean_merge"] is False
    assert cw["conflict_count"] == 1
    assert cw["merged_snapshot"]["title"] == "client-title"
    assert sw["merged_snapshot"]["title"] == "server-title"


def test_canonical_snapshot_hash_order_independent() -> None:
    h1 = canonical_snapshot_hash({"b": 2, "a": {"y": 2, "x": 1}})
    h2 = canonical_snapshot_hash({"a": {"x": 1, "y": 2}, "b": 2})
    assert h1["sha256"] == h2["sha256"]
    assert h1["leaf_count"] == 3


def test_error_handling_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        apply_json_patch({"a": 1}, [{"op": "move", "path": "/a"}])
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})

    out = handle_tool_call("compute_json_patch", {"client_snapshot": {"x": 1}, "server_snapshot": {"x": 1}})
    assert out["in_sync"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
