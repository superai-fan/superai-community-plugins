"""Tests for memory-merge-3way plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import memory_merge_3way as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-memory-merge-3way"
    assert manifest["slug"] == "memory-merge-3way"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_clean_disjoint_merge() -> None:
    base = {"city": "Tokyo", "role": "dev", "tags": ["a", "b"]}
    ours = {"city": "Osaka", "role": "dev", "tags": ["a", "b", "c"]}
    theirs = {"city": "Tokyo", "role": "lead", "tags": ["b", "d"]}
    res = mod.merge_three_way(base, ours, theirs)
    assert res["clean"] is True
    assert res["merged"]["city"] == "Osaka"
    assert res["merged"]["role"] == "lead"
    assert res["merged"]["tags"] == ["b", "c", "d"]


def test_manual_conflict_and_resolution() -> None:
    base = {"profile": {"tz": "UTC"}}
    ours = {"profile": {"tz": "UTC+8"}}
    theirs = {"profile": {"tz": "UTC+9"}}
    res = mod.merge_three_way(base, ours, theirs, strategy="manual")
    assert res["clean"] is False
    assert res["unresolved_count"] == 1
    assert res["merged"]["profile"]["tz"]["__conflict__"] is True

    fixed = mod.apply_resolutions(res["merged"], {"profile.tz": "UTC+8"})
    assert fixed["merged"]["profile"]["tz"] == "UTC+8"


def test_strategies_ours_theirs_non_null() -> None:
    base = {"note": "old"}
    ours = {"note": None}
    theirs = {"note": "fresh"}
    assert mod.merge_three_way(base, ours, theirs, strategy="ours")["merged"]["note"] is None
    assert mod.merge_three_way(base, ours, theirs, strategy="theirs")["merged"]["note"] == "fresh"
    assert mod.merge_three_way(base, ours, theirs, strategy="prefer_non_null")["merged"]["note"] == "fresh"


def test_merge_lists_standalone() -> None:
    ml = mod.merge_lists(["x", "y"], ["y", "z"], ["x", "w"])
    assert ml["merged"] == ["z", "w"]
    assert ml["removed_by_ours"] == ["x"]
    assert ml["removed_by_theirs"] == ["y"]


def test_detect_conflicts_and_diff() -> None:
    c = mod.detect_conflicts({"k": 1}, {"k": 2}, {"k": 3})
    assert c["conflict_count"] == 1

    d = mod.diff_objects({"a": 1, "b": {"x": 1}}, {"a": 2, "b": {"x": 1, "y": 2}})
    assert d["change_count"] == 2


def test_validation_errors() -> None:
    assert mod.handle_tool("merge_three_way", {"base": {}, "ours": {}, "theirs": {}, "strategy": "bad"})["ok"] is False
    assert mod.handle_tool("merge_lists", {"base": "nope", "ours": [], "theirs": []})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"base": {"a": 1}, "ours": {"a": 2}, "theirs": {"a": 1}}
    assert mod.main(["--tool", "merge_three_way", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["merged"]["a"] == 2
