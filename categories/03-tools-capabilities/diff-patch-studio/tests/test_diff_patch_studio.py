"""Tests for diff-patch-studio plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import diff_patch_studio as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-diff-patch-studio"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_generate_unified_diff_and_side_by_side() -> None:
    old = "alpha\nbeta\ngamma\ndelta\n"
    new = "alpha\nBETA\ngamma\ndelta\nepsilon\n"
    res = mod.generate_unified_diff(old, new, context_lines=1, include_side_by_side=True)
    assert res["identical"] is False
    assert res["stats"]["hunks"] >= 1
    assert res["stats"]["insertions"] == 2
    assert res["stats"]["deletions"] == 1
    assert any(row["kind"] == "replace" for row in res["side_by_side"])


def test_parse_unified_diff_structure_and_stats() -> None:
    diff = (
        "--- a/app.cfg\n"
        "+++ b/app.cfg\n"
        "@@ -1,3 +1,3 @@ section\n"
        " port=8080\n"
        "-debug=true\n"
        "+debug=false\n"
        " workers=4\n"
    )
    parsed = mod.parse_unified_diff(diff)
    assert parsed["from_file"] == "a/app.cfg"
    assert parsed["to_file"] == "b/app.cfg"
    assert parsed["stats"]["hunks"] == 1
    assert parsed["stats"]["insertions"] == 1
    assert parsed["stats"]["deletions"] == 1
    assert parsed["hunks"][0]["section"] == "section"


def test_apply_and_reverse_unified_patch_roundtrip() -> None:
    old = "line1\nline2\nline3\nline4\nline5\n"
    new = "line1\nLINE2\nline3\nline4\nline5\nline6\n"
    diff = mod.generate_unified_diff(old, new, context_lines=1)["diff"]

    applied = mod.apply_unified_patch(old, diff, reverse=False)
    assert applied["patched_text"] == new
    assert applied["hunks_applied"] >= 1

    reverted = mod.apply_unified_patch(new, diff, reverse=True)
    assert reverted["patched_text"] == old


def test_apply_unified_patch_detects_context_mismatch() -> None:
    old = "a\nb\nc\n"
    new = "a\nB\nc\n"
    diff = mod.generate_unified_diff(old, new, context_lines=1)["diff"]
    out = mod.handle_tool("apply_unified_patch", {"source_text": "x\nb\nc\n", "diff_text": diff})
    assert out["ok"] is False
    assert "mismatch" in out["error"]


def test_json_diff_and_patch_rfc6902_roundtrip_with_escaping() -> None:
    old = {"a/b": 1, "t~x": "old", "arr": [1, 2, 3], "drop": True}
    new = {"a/b": 2, "t~x": "old", "arr": [1, 9], "add": "ok"}
    diff = mod.json_diff_rfc6902(old, new)
    assert diff["equal"] is False
    assert any(op["path"] == "/a~1b" and op["op"] == "replace" for op in diff["patch"])
    patched = mod.json_patch_rfc6902(old, diff["patch"])
    assert patched["document"] == new
    # Ensure immutability
    assert old["a/b"] == 1 and "drop" in old


def test_json_patch_rfc6902_test_move_copy_and_rollback() -> None:
    doc = {"user": {"name": "Ada"}, "items": [10]}
    ops = [
        {"op": "test", "path": "/user/name", "value": "Ada"},
        {"op": "copy", "from": "/user/name", "path": "/backup"},
        {"op": "move", "from": "/user/name", "path": "/user/handle"},
        {"op": "add", "path": "/items/-", "value": 20},
    ]
    res = mod.json_patch_rfc6902(doc, ops)
    assert res["document"]["backup"] == "Ada"
    assert res["document"]["user"]["handle"] == "Ada"
    assert res["document"]["items"] == [10, 20]

    bad_ops = [
        {"op": "add", "path": "/temp", "value": 1},
        {"op": "test", "path": "/user/name", "value": "Wrong"},
    ]
    assert mod.handle_tool("json_patch_rfc6902", {"document": doc, "patch": bad_ops})["ok"] is False
    assert "temp" not in doc


def test_parse_invalid_count_and_error_handling() -> None:
    bad_diff = "@@ -1,5 +1,1 @@\n-onlyone\n+onlyone\n"
    assert mod.handle_tool("parse_unified_diff", {"diff_text": bad_diff})["ok"] is False
    assert mod.handle_tool("generate_unified_diff", {"old_text": "a", "new_text": "b", "context_lines": -1})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False

    ok = mod.handle_tool("json_diff_rfc6902", {"old": {"k": 1}, "new": {"k": 1}})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "json_diff_rfc6902"
    assert ok["result"]["equal"] is True


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"old": {"x": 1}, "new": {"x": 2}})
    assert mod.main(["--tool", "json_diff_rfc6902", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["op_count"] == 1
