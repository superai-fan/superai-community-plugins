"""Tests for superai-raft-term-sim."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import raft_term_sim as mod  # noqa: E402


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
    assert manifest["id"] == "superai-raft-term-sim"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_calc_quorum_safety() -> None:
    odd = mod.handle_tool("calc_quorum_safety", {"node_count": 5})
    assert odd["result"]["quorum_size"] == 3
    assert odd["result"]["max_tolerable_failures"] == 2
    assert odd["result"]["symmetric_split_possible"] is False

    even = mod.handle_tool("calc_quorum_safety", {"node_count": 4})
    assert even["result"]["quorum_size"] == 3
    assert even["result"]["max_tolerable_failures"] == 1
    assert even["result"]["symmetric_split_possible"] is True


def test_simulate_election_log_freshness_rule() -> None:
    nodes = [
        {"id": "n1", "last_log_term": 2, "last_log_index": 5},
        {"id": "n2", "last_log_term": 2, "last_log_index": 8},
        {"id": "n3", "last_log_term": 2, "last_log_index": 8},
    ]
    stale = mod.handle_tool("simulate_election", {"nodes": nodes, "candidate": "n1", "current_term": 2})
    assert stale["ok"] is True
    assert stale["result"]["elected"] is False

    fresh = mod.handle_tool("simulate_election", {"nodes": nodes, "candidate": "n2", "current_term": 2})
    assert fresh["ok"] is True
    assert fresh["result"]["elected"] is True
    assert fresh["result"]["new_term"] == 3


def test_simulate_replication_majority_commit() -> None:
    res = mod.handle_tool(
        "simulate_replication",
        {"node_count": 5, "leader_commit_index": 10, "entries": 5, "follower_acks": {"f1": 15, "f2": 13, "f3": 11, "f4": 10}},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["new_commit_index"] == 13
    assert data["entries_committed"] == 3
    assert data["entries_pending"] == 2


def test_simulate_partition_heal() -> None:
    res = mod.handle_tool(
        "simulate_partition_heal",
        {"nodes": ["n1", "n2", "n3", "n4", "n5"], "leader": "n1", "minority": ["n1", "n2"], "base_term": 4, "minority_writes": 2, "majority_writes": 5},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["split_brain_prevented"] is True
    assert data["stale_leader_stepped_down"] is True
    assert data["post_heal_term"] == 5
    assert data["rolled_back_uncommitted"] == 2


def test_audit_raft_config() -> None:
    good = mod.handle_tool("audit_raft_config", {"config": {"node_count": 5, "heartbeat_interval_ms": 50, "election_timeout_min_ms": 300, "election_timeout_max_ms": 600, "pre_vote": True}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_raft_config", {"config": {"node_count": 2, "heartbeat_interval_ms": 100, "election_timeout_min_ms": 150, "election_timeout_max_ms": 150}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("calc_quorum_safety", {"node_count": 0})["ok"] is False
    assert mod.handle_tool("simulate_election", {"nodes": ["n1"], "candidate": "n9"})["ok"] is False
    assert mod.handle_tool("simulate_partition_heal", {"nodes": ["n1", "n2"], "leader": "n1", "minority": ["n1"]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-raft-term-sim"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"node_count": 5})
    assert mod.main(["--tool", "calc_quorum_safety", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "calc_quorum_safety", "--args", "{bad"]) == 2
