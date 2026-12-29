import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-rope-text-buffer"
    assert data["slug"] == "rope-text-buffer"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_apply_edits_insert_delete_replace():
    resp = handle_tool(
        "apply_edits",
        {
            "text": "hello world",
            "leaf_size": 4,
            "edits": [
                {"op": "insert", "pos": 5, "text": " brave"},
                {"op": "replace", "start": 12, "end": 17, "text": "agent"},
                {"op": "delete", "start": 0, "end": 6},
            ],
        },
    )
    assert resp["ok"] is True
    assert resp["result"]["text"] == "brave agent"


def test_slice_text_touches_subset_of_leaves():
    long_text = "abcdefghijklmnopqrstuvwxyz0123456789" * 3
    resp = handle_tool("slice_text", {"text": long_text, "ranges": [[4, 10], [40, 48]], "leaf_size": 8})
    assert resp["ok"] is True
    s0 = resp["result"]["slices"][0]
    assert s0["text"] == long_text[4:10]
    assert s0["leaves_touched"] < s0["total_leaves"]


def test_split_and_concat():
    sp = handle_tool("split_concat", {"mode": "split", "text": "abcdef123456", "index": 6, "leaf_size": 4})
    assert sp["ok"] is True
    assert sp["result"]["left_text"] == "abcdef"
    assert sp["result"]["right_text"] == "123456"

    cn = handle_tool("split_concat", {"mode": "concat", "chunks": ["part1-", "part2-", "part3"], "leaf_size": 4})
    assert cn["ok"] is True
    assert cn["result"]["text"] == "part1-part2-part3"


def test_undo_redo_replay_snapshots():
    resp = handle_tool(
        "undo_redo_replay",
        {
            "text": "alpha",
            "leaf_size": 4,
            "ops": [
                {"op": "snapshot", "name": "v1"},
                {"op": "insert", "pos": 5, "text": " beta"},
                {"op": "snapshot", "name": "v2"},
                {"op": "delete", "start": 0, "end": 6},
                {"op": "restore", "name": "v1"},
            ],
        },
    )
    assert resp["ok"] is True
    assert resp["result"]["final_text"] == "alpha"


def test_inspect_structure_balanced():
    resp = handle_tool("inspect_structure", {"text": "A" * 128, "leaf_size": 16})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["leaf_count"] == 8
    assert res["needs_rebalance"] is False


def test_empty_rope_operations():
    resp = handle_tool("apply_edits", {"text": "", "edits": [{"op": "insert", "pos": 0, "text": "fresh"}]})
    assert resp["ok"] is True
    assert resp["result"]["text"] == "fresh"


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("apply_edits", {"text": "abc", "edits": [{"op": "delete", "start": 2, "end": 1}]})["ok"] is False
    assert handle_tool("undo_redo_replay", {"ops": [{"op": "restore", "name": "missing"}]})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "inspect_structure", "--args", json.dumps({"text": "hello world", "leaf_size": 4})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "inspect_structure", "--args", "{bad"])
    assert rc_bad == 2
