"""Tests for cidr-subnet-planner plugin (RFC 5737 / RFC 3849 documentation blocks only)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cidr_subnet_planner as mod

NET_A = "192.0.2.0/24"
NET_B = "198.51.100.0/24"
NET_V6 = "2001:db8::/32"


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-cidr-subnet-planner"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_inspect_cidr_ipv4_and_ipv6() -> None:
    v4 = mod.inspect_cidr(NET_A)
    assert v4["version"] == 4
    assert v4["usable_hosts"] == 254
    assert v4["first_usable"] == "192.0.2.1"
    assert v4["last_usable"] == "192.0.2.254"

    p31 = mod.inspect_cidr("192.0.2.0/31")
    assert p31["usable_hosts"] == 2

    v6 = mod.inspect_cidr(NET_V6)
    assert v6["version"] == 6
    assert v6["prefix_length"] == 32


def test_split_subnet_by_prefix_and_count() -> None:
    by_pref = mod.split_subnet(NET_A, new_prefix=26)
    assert by_pref["total_subnets"] == 4
    assert [s["cidr"] for s in by_pref["subnets"]] == [
        "192.0.2.0/26", "192.0.2.64/26", "192.0.2.128/26", "192.0.2.192/26"
    ]

    by_cnt = mod.split_subnet(NET_B, count=3)
    assert by_cnt["new_prefix"] == 26
    assert by_cnt["total_subnets"] == 4


def test_summarize_cidrs_collapses_contiguous_blocks() -> None:
    res = mod.summarize_cidrs(["192.0.2.0/26", "192.0.2.64/26", "192.0.2.128/25", "2001:db8:0::/48", "2001:db8:1::/48"])
    assert res["ipv4"] == ["192.0.2.0/24"]
    assert res["ipv6"] == ["2001:db8::/47"]
    assert res["reduction_count"] == 3


def test_check_overlaps_and_membership() -> None:
    res = mod.check_overlaps(
        ["192.0.2.0/24", "192.0.2.0/26", "192.0.2.0/24", "203.0.113.0/24"],
        addresses=["192.0.2.10", "198.51.100.5"],
    )
    assert res["has_overlaps"] is True
    rels = {o["relation"] for o in res["overlaps"]}
    assert "contains" in rels and "duplicate" in rels
    assert res["membership"][0]["covered"] is True
    assert len(res["membership"][0]["matched_cidrs"]) == 3
    assert res["membership"][1]["covered"] is False


def test_plan_vlsm_packing_and_overflow() -> None:
    res = mod.plan_vlsm(
        NET_A,
        [
            {"name": "app", "hosts": 50},
            {"name": "db", "hosts": 25},
            {"name": "dmz", "hosts": 100},
            {"name": "p2p", "hosts": 2},
        ],
    )
    assert res["allocated_count"] == 4
    assert res["unallocated_count"] == 0
    by_name = {a["name"]: a for a in res["allocations"]}
    assert by_name["dmz"]["cidr"] == "192.0.2.0/25"
    assert by_name["app"]["cidr"] == "192.0.2.128/26"
    assert by_name["db"]["cidr"] == "192.0.2.192/27"
    assert by_name["p2p"]["cidr"] == "192.0.2.224/31"
    assert len(res["remaining_blocks"]) >= 1


def test_plan_vlsm_reports_unallocated_when_full() -> None:
    res = mod.plan_vlsm("192.0.2.0/26", [{"name": "a", "hosts": 40}, {"name": "b", "hosts": 40}])
    assert res["allocated_count"] == 1
    assert res["unallocated_count"] == 1


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("inspect_cidr", {"cidr": "999.0.0.0/24"})["ok"] is False
    assert mod.handle_tool("split_subnet", {"cidr": NET_A, "new_prefix": 16})["ok"] is False
    assert mod.handle_tool("split_subnet", {"cidr": NET_A})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("inspect_cidr", {"cidr": NET_B})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "inspect_cidr"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"cidr": NET_A, "new_prefix": 25})
    assert mod.main(["--tool", "split_subnet", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_subnets"] == 2
