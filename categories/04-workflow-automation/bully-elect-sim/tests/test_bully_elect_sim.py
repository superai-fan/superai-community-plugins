"""Tests for superai-bully-elect-sim."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import bully_elect_sim as mod  # noqa: E402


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
    assert manifest["id"] == "superai-bully-elect-sim"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_sim_bully_election() -> None:
    res = mod.handle_tool("sim_bully_election", {"node_ids": [1, 2, 3, 4, 5], "initiator": 1, "crashed": [5]})
    assert res["ok"] is True
    assert res["result"]["leader"] == 4
    assert res["result"]["total_messages"] > 0


def test_sim_ring_election() -> None:
    res = mod.handle_tool("sim_ring_election", {"node_ids": [1, 2, 3, 4, 5], "initiator": 2, "crashed": [5]})
    assert res["ok"] is True
    assert res["result"]["leader"] == 4
    assert res["result"]["alive_count"] == 4


def test_compare_election_algos() -> None:
    res = mod.handle_tool("compare_election_algos", {"node_ids": [1, 2, 3, 4, 5, 6, 7, 8], "initiator": 1})
    assert res["ok"] is True
    assert res["result"]["leader_agree"] is True
    assert res["result"]["lower_message_algo"] == "chang_roberts_ring"


def test_sim_crash_recovery() -> None:
    res = mod.handle_tool("sim_crash_recovery", {"node_ids": [1, 2, 3, 4, 5], "failed_leader": 5, "rejoin_node": 5, "algorithm": "bully"})
    assert res["ok"] is True
    assert res["result"]["failover_leader"] == 4
    assert res["result"]["rejoin_leader"] == 5
    assert res["result"]["rejoin_preempted"] is True


def test_audit_election_config() -> None:
    good = mod.handle_tool("audit_election_config", {"config": {"algorithm": "chang_roberts_ring", "node_count": 10, "heartbeat_timeout_ms": 500}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_election_config", {"config": {"algorithm": "bully", "node_count": 40}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("sim_bully_election", {"node_ids": [], "initiator": 1})["ok"] is False
    assert mod.handle_tool("sim_ring_election", {"node_ids": [1, 1], "initiator": 1})["ok"] is False
    assert mod.handle_tool("sim_bully_election", {"node_ids": [1, 2], "initiator": 2, "crashed": [2]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-bully-elect-sim"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"node_ids": [1, 2, 3], "initiator": 1})
    assert mod.main(["--tool", "compare_election_algos", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "compare_election_algos", "--args", "{bad"]) == 2
