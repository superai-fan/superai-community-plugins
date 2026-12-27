"""Tests for chat-branch-rewind plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chat_branch_rewind as mod  # noqa: E402


def _build_branched_tree() -> dict:
    res = mod.handle_tool(
        "apply_branch_ops",
        {
            "ops": [
                {"op": "append", "role": "user", "content": "Define architecture"},
                {"op": "append", "role": "assistant", "content": "Option A and Option B"},
                {"op": "checkpoint", "name": "fork-point"},
                {"op": "branch", "name": "alt", "from": "fork-point"},
                {"op": "append", "role": "user", "content": "Go with Option A"},
                {"op": "checkout", "name": "alt"},
                {"op": "append", "role": "user", "content": "Go with Option B"},
                {"op": "append", "role": "assistant", "content": "Option B plan ready"},
            ]
        },
    )
    assert res["ok"] is True
    return res["result"]["tree"]


def test_apply_ops_and_checkpoints() -> None:
    tree = _build_branched_tree()
    assert tree["active_branch"] == "alt"
    assert "fork-point" in tree["checkpoints"]
    assert len(tree["nodes"]) == 5
    assert all(len(n["hash"]) == 16 for n in tree["nodes"].values())


def test_diff_branches_finds_lca() -> None:
    tree = _build_branched_tree()
    res = mod.handle_tool("diff_branches", {"tree": tree, "branch_a": "main", "branch_b": "alt"})
    assert res["ok"] is True
    data = res["result"]
    assert data["common_ancestor"] == "n2"
    assert data["shared_depth"] == 2
    assert data["identical"] is False
    assert len(data["only_in_a"]) == 1
    assert len(data["only_in_b"]) == 2
    assert data["only_in_a"][0]["content"] == "Go with Option A"


def test_safe_rewind_creates_backup_branch() -> None:
    tree = _build_branched_tree()
    res = mod.handle_tool(
        "rewind_to_checkpoint",
        {"tree": tree, "target": "fork-point", "branch": "alt", "create_backup": True},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["new_head"] == "n2"
    assert data["rolled_back_count"] == 2
    assert data["backup_branch"] is not None
    assert data["backup_branch"] in data["tree"]["branches"]
    assert len(data["active_messages"]) == 2


def test_rewind_without_backup_and_by_node_id() -> None:
    tree = _build_branched_tree()
    res = mod.handle_tool(
        "rewind_to_checkpoint",
        {"tree": tree, "target": "n1", "branch": "main", "create_backup": False},
    )
    assert res["ok"] is True
    assert res["result"]["backup_branch"] is None
    assert res["result"]["new_head"] == "n1"
    assert res["result"]["rolled_back_count"] == 2


def test_error_handling_and_unknown_tool() -> None:
    tree = _build_branched_tree()
    assert mod.handle_tool("diff_branches", {"tree": tree, "branch_a": "main", "branch_b": "nope"})["ok"] is False
    assert mod.handle_tool("rewind_to_checkpoint", {"tree": tree, "target": "missing-cp"})["ok"] is False
    assert mod.handle_tool("apply_branch_ops", {"ops": [{"op": "invalid_op"}]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main() -> None:
    assert mod.main(["--list-tools"]) == 0
    payload = json.dumps({"ops": [{"op": "append", "role": "user", "content": "hi"}]})
    assert mod.main(["--tool", "apply_branch_ops", "--args", payload]) == 0
    assert mod.main(["--tool", "apply_branch_ops", "--args", "{bad"]) == 2


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == "superai-chat-branch-rewind"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
