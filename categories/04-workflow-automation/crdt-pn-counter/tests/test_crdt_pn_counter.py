"""Tests for superai-crdt-pn-counter."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import crdt_pn_counter as mod  # noqa: E402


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
    assert manifest["id"] == "superai-crdt-pn-counter"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_sim_pn_counter() -> None:
    res = mod.handle_tool(
        "sim_pn_counter",
        {"replicas": ["r1", "r2"], "ops": [{"replica": "r1", "delta": 10}, {"replica": "r2", "delta": -3}, {"replica": "r1", "delta": -2}]},
    )
    assert res["ok"] is True
    assert res["result"]["converged_value"] == 5


def test_sim_or_set_add_wins() -> None:
    res = mod.handle_tool(
        "sim_or_set",
        {
            "replicas": ["r1", "r2"],
            "ops": [
                {"replica": "r1", "op": "add", "item": "x", "tag": "t1"},
                {"replica": "r2", "op": "add", "item": "x", "tag": "t2"},
                {"replica": "r1", "op": "remove", "item": "x", "observed_tags": ["t1"]},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["converged_elements"] == ["x"]


def test_sim_lww_register() -> None:
    res = mod.handle_tool(
        "sim_lww_register",
        {
            "writes": [
                {"value": "old", "ts": 10, "replica": "a"},
                {"value": "tie_low", "ts": 20, "replica": "a"},
                {"value": "tie_high", "ts": 20, "replica": "b"},
            ]
        },
    )
    assert res["ok"] is True
    assert res["result"]["winner"]["value"] == "tie_high"
    assert res["result"]["order_independent"] is True


def test_verify_merge_laws() -> None:
    states = [
        {"pos": {"a": 1, "b": 0}, "neg": {"a": 0, "b": 2}},
        {"pos": {"a": 0, "b": 3}, "neg": {"a": 1, "b": 0}},
        {"pos": {"a": 2, "b": 1}, "neg": {"a": 0, "b": 1}},
    ]
    res = mod.handle_tool("verify_merge_laws", {"crdt_type": "pn_counter", "states": states})
    assert res["ok"] is True
    assert res["result"]["all_laws_hold"] is True


def test_simulate_partition_sync() -> None:
    res = mod.handle_tool(
        "simulate_partition_sync",
        {
            "group_alpha": ["r1"],
            "group_beta": ["r2"],
            "ops": [{"replica": "r1", "delta": 7}, {"replica": "r2", "delta": 4}, {"replica": "r2", "delta": -2}],
        },
    )
    assert res["ok"] is True
    assert res["result"]["diverged"] is True
    assert res["result"]["converged_value_after"] == 9


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("sim_pn_counter", {"replicas": ["r1"], "ops": [{"replica": "r1", "delta": -1}], "mode": "g_counter"})["ok"] is False
    assert mod.handle_tool("sim_or_set", {"replicas": ["r1"], "ops": [{"replica": "r1", "op": "remove", "item": "x"}], "mode": "g_set"})["ok"] is False
    assert mod.handle_tool("verify_merge_laws", {"crdt_type": "bad", "states": [{}, {}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-crdt-pn-counter"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"replicas": ["r1"], "ops": [{"replica": "r1", "delta": 3}]})
    assert mod.main(["--tool", "sim_pn_counter", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "sim_pn_counter", "--args", "{bad"]) == 2
