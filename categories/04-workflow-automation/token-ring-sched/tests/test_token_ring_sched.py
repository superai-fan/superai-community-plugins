"""Tests for superai-token-ring-sched."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import token_ring_sched as mod  # noqa: E402


def _keys() -> list[str]:
    return [f"key-{i}" for i in range(200)]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == "superai-token-ring-sched"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_assign_ketama_ring() -> None:
    res = mod.handle_tool("assign_ketama_ring", {"keys": _keys(), "nodes": ["n1", "n2", "n3", "n4"], "vnodes": 64})
    assert res["ok"] is True
    assert res["result"]["stats"]["load_cv"] < 0.35


def test_assign_jump_hash() -> None:
    res = mod.handle_tool("assign_jump_hash", {"keys": _keys(), "bucket_count": 4})
    assert res["ok"] is True
    assert sum(res["result"]["stats"]["counts"].values()) == 200


def test_assign_rendezvous_hrw() -> None:
    res = mod.handle_tool("assign_rendezvous_hrw", {"keys": _keys(), "nodes": ["a", "b", "c", "d"]})
    assert res["ok"] is True
    assert res["result"]["stats"]["max_to_mean_ratio"] < 1.5


def test_measure_churn_movement() -> None:
    res = mod.handle_tool(
        "measure_churn_movement",
        {"keys": _keys(), "nodes_before": ["n1", "n2", "n3"], "nodes_after": ["n1", "n2", "n3", "n4"], "algorithm": "rendezvous_hrw"},
    )
    assert res["ok"] is True
    assert 10.0 <= res["result"]["movement_pct"] <= 40.0


def test_compare_hash_algorithms() -> None:
    res = mod.handle_tool("compare_hash_algorithms", {"keys": _keys(), "nodes": ["n1", "n2", "n3", "n4"]})
    assert res["ok"] is True
    assert set(res["result"]["comparison"].keys()) == {"ketama", "jump_hash", "rendezvous_hrw"}


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("assign_ketama_ring", {"keys": [], "nodes": ["a"]})["ok"] is False
    assert mod.handle_tool("assign_jump_hash", {"keys": ["k"], "bucket_count": 0})["ok"] is False
    assert mod.handle_tool("measure_churn_movement", {"keys": ["k"], "nodes_before": ["a"], "nodes_after": ["b"], "algorithm": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-token-ring-sched"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"keys": ["a", "b", "c"], "bucket_count": 3})
    assert mod.main(["--tool", "assign_jump_hash", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "assign_jump_hash", "--args", "{bad"]) == 2
