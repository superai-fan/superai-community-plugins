"""Tests for superai-paxos-quorum-sim."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import paxos_quorum_sim as mod  # noqa: E402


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
    assert manifest["id"] == "superai-paxos-quorum-sim"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_simulate_paxos_round_adopts_prior() -> None:
    acceptors = [
        {"id": "a1", "promised_ballot": 2, "accepted_ballot": 2, "accepted_value": "prior_val"},
        {"id": "a2", "promised_ballot": 1, "accepted_ballot": 0, "accepted_value": None},
        {"id": "a3", "promised_ballot": 0, "accepted_ballot": 0, "accepted_value": None},
    ]
    res = mod.handle_tool("simulate_paxos_round", {"acceptors": acceptors, "ballot": 3, "proposed_value": "new_val"})
    assert res["ok"] is True
    data = res["result"]
    assert data["committed"] is True
    assert data["adopted_existing_value"] is True
    assert data["chosen_value"] == "prior_val"


def test_simulate_paxos_round_prepare_fail() -> None:
    res = mod.handle_tool("simulate_paxos_round", {"acceptors": ["a1", "a2", "a3"], "ballot": 1, "proposed_value": "x", "reachable": ["a1"]})
    assert res["ok"] is True
    assert res["result"]["committed"] is False
    assert res["result"]["phase_reached"] == "prepare_failed"


def test_simulate_dueling_proposers() -> None:
    live = mod.handle_tool("simulate_dueling_proposers", {"node_count": 3, "rounds": 4})
    assert live["result"]["livelocked"] is True
    assert live["result"]["rounds_executed"] == 4

    ok = mod.handle_tool("simulate_dueling_proposers", {"node_count": 3, "rounds": 6, "resolve_on_round": 3})
    assert ok["result"]["decided"] is True
    assert ok["result"]["decided_round"] == 3


def test_check_flexible_quorum_and_availability() -> None:
    safe = mod.handle_tool("check_flexible_quorum", {"node_count": 5, "read_quorum": 2, "write_quorum": 4})
    assert safe["result"]["strict_safe"] is True
    assert safe["result"]["max_read_failures"] == 3

    unsafe = mod.handle_tool("check_flexible_quorum", {"node_count": 5, "read_quorum": 2, "write_quorum": 2})
    assert unsafe["result"]["strict_safe"] is False

    avail = mod.handle_tool("calc_quorum_availability", {"node_count": 5, "read_quorum": 2, "write_quorum": 4, "node_up_prob": 0.99})
    assert avail["result"]["read_availability"] > avail["result"]["write_availability"]


def test_audit_quorum_policy() -> None:
    good = mod.handle_tool("audit_quorum_policy", {"policy": {"node_count": 5, "read_quorum": 3, "write_quorum": 3, "randomized_backoff": True}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_quorum_policy", {"policy": {"node_count": 4, "read_quorum": 2, "write_quorum": 2}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("simulate_paxos_round", {"acceptors": [], "ballot": 1, "proposed_value": "x"})["ok"] is False
    assert mod.handle_tool("check_flexible_quorum", {"node_count": 3, "read_quorum": 4, "write_quorum": 2})["ok"] is False
    assert mod.handle_tool("calc_quorum_availability", {"node_count": 3, "read_quorum": 2, "write_quorum": 2, "node_up_prob": 1.5})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-paxos-quorum-sim"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"node_count": 5, "read_quorum": 2, "write_quorum": 4})
    assert mod.main(["--tool", "check_flexible_quorum", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "check_flexible_quorum", "--args", "{bad"]) == 2
