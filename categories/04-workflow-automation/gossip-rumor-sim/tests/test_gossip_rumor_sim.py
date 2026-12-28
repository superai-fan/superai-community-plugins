"""Tests for superai-gossip-rumor-sim."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import gossip_rumor_sim as mod  # noqa: E402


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
    assert manifest["id"] == "superai-gossip-rumor-sim"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_sim_gossip_spread_converges() -> None:
    res = mod.handle_tool("sim_gossip_spread", {"node_count": 32, "fanout": 3, "mode": "push_pull", "seed": 7})
    assert res["ok"] is True
    assert res["result"]["converged"] is True
    assert res["result"]["converged_round"] <= 10


def test_compare_gossip_modes() -> None:
    res = mod.handle_tool("compare_gossip_modes", {"node_count": 32, "fanout": 3, "seed": 11})
    assert res["ok"] is True
    assert len(res["result"]["comparison"]) == 3
    assert res["result"]["fastest_mode"] in {"push", "pull", "push_pull"}


def test_sim_partition_merge() -> None:
    res = mod.handle_tool("sim_partition_merge", {"group_alpha_size": 10, "group_beta_size": 10, "fanout": 3, "seed": 3})
    assert res["ok"] is True
    assert res["result"]["converged"] is True
    assert res["result"]["final_infected"] == 20


def test_estimate_swim_overhead() -> None:
    res = mod.handle_tool("estimate_swim_overhead", {"node_count": 100, "protocol_period_sec": 1.0, "indirect_k": 3, "packet_drop_prob": 0.05})
    assert res["ok"] is True
    assert res["result"]["cluster_msgs_per_sec"] > 200
    assert 0.0 <= res["result"]["false_suspicion_prob"] < 0.01


def test_audit_gossip_config() -> None:
    good = mod.handle_tool("audit_gossip_config", {"config": {"node_count": 50, "fanout": 3, "protocol_period_sec": 1.0, "suspicion_multiplier": 4}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_gossip_config", {"config": {"node_count": 50, "fanout": 1, "protocol_period_sec": 10.0}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("sim_gossip_spread", {"node_count": 1})["ok"] is False
    assert mod.handle_tool("sim_gossip_spread", {"node_count": 10, "mode": "bad"})["ok"] is False
    assert mod.handle_tool("estimate_swim_overhead", {"node_count": 10, "protocol_period_sec": 0})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-gossip-rumor-sim"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"node_count": 16, "fanout": 2, "seed": 1})
    assert mod.main(["--tool", "sim_gossip_spread", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "sim_gossip_spread", "--args", "{bad"]) == 2
