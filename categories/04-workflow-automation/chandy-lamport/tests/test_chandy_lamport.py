"""Tests for superai-chandy-lamport."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chandy_lamport as mod  # noqa: E402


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
    assert manifest["id"] == "superai-chandy-lamport"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_sim_global_snapshot_captures_in_transit() -> None:
    res = mod.handle_tool(
        "sim_global_snapshot",
        {
            "nodes": ["n1", "n2"],
            "initial_balances": {"n1": 100, "n2": 100},
            "initiator": "n1",
            "events": [
                {"op": "send", "from": "n2", "to": "n1", "amount": 25, "id": "m1"},
                {"op": "marker", "from": "n1", "to": "n2"},
                {"op": "recv", "from": "n2", "to": "n1", "id": "m1"},
            ],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["complete"] is True
    assert data["in_transit_count"] == 1
    assert data["in_transit_total"] == 25.0
    assert data["conservation_ok"] is True


def test_verify_consistent_cut() -> None:
    ok = mod.handle_tool("verify_consistent_cut", {"messages": [{"id": "m1"}], "cut_sent": ["m1"], "cut_received": []})
    assert ok["result"]["consistent"] is True
    assert ok["result"]["in_transit_ids"] == ["m1"]

    bad = mod.handle_tool("verify_consistent_cut", {"messages": [{"id": "m1"}], "cut_sent": [], "cut_received": ["m1"]})
    assert bad["result"]["consistent"] is False


def test_check_token_conservation() -> None:
    res = mod.handle_tool("check_token_conservation", {"node_states": {"n1": 40, "n2": 50}, "in_transit": [{"amount": 10}], "expected_total": 100})
    assert res["result"]["conserved"] is True
    bad = mod.handle_tool("check_token_conservation", {"node_states": {"n1": 40, "n2": 45}, "in_transit": [{"amount": 10}], "expected_total": 100})
    assert bad["result"]["conserved"] is False


def test_check_snapshot_topology() -> None:
    ring = [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n3"}, {"from": "n3", "to": "n1"}]
    assert mod.handle_tool("check_snapshot_topology", {"nodes": ["n1", "n2", "n3"], "channels": ring})["result"]["strongly_connected"] is True
    line = [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n3"}]
    assert mod.handle_tool("check_snapshot_topology", {"nodes": ["n1", "n2", "n3"], "channels": line})["result"]["strongly_connected"] is False


def test_reconstruct_recovery_state() -> None:
    res = mod.handle_tool("reconstruct_recovery_state", {"node_states": {"n1": 100, "n2": 75}, "in_transit": [{"to": "n1", "amount": 25}]})
    assert res["ok"] is True
    assert res["result"]["recovered_states"] == {"n1": 125.0, "n2": 75.0}


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("sim_global_snapshot", {"nodes": ["n1"], "initial_balances": {}, "initiator": "n9", "events": []})["ok"] is False
    assert mod.handle_tool("reconstruct_recovery_state", {"node_states": {"n1": 10}, "in_transit": [{"to": "bad", "amount": 1}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-chandy-lamport"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"node_states": {"n1": 50}, "in_transit": [{"amount": 50}], "expected_total": 100})
    assert mod.main(["--tool", "check_token_conservation", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "check_token_conservation", "--args", "{bad"]) == 2
