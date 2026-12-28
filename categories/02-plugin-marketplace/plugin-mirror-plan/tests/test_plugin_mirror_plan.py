"""Tests for plugin-mirror-plan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_mirror_plan as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

H_A = "a" * 64
H_B = "b" * 64
H_C = "c" * 64

PRIMARY = [
    {"id": "same", "version": "1.0.0", "sha256": H_A, "size_bytes": 10000},
    {"id": "upd", "version": "2.0.0", "sha256": H_B, "size_bytes": 5000},
    {"id": "new", "version": "1.0.0", "sha256": H_C, "size_bytes": 5000},
]

MIRROR = [
    {"id": "same", "version": "1.0.0", "sha256": H_A, "size_bytes": 10000},
    {"id": "upd", "version": "1.0.0", "sha256": H_A, "size_bytes": 4000},
    {"id": "old", "version": "0.9.0", "sha256": H_C, "size_bytes": 2000},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-mirror-plan"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_diff_primary_vs_mirror() -> None:
    res = mod.diff_primary_vs_mirror(PRIMARY, MIRROR)
    assert res["in_sync"] == ["same"]
    assert res["to_upload"] == ["new"]
    assert res["to_remove"] == ["old"]
    assert res["to_update"] == [{"id": "upd", "from": "1.0.0", "to": "2.0.0"}]


def test_estimate_delta_transfer() -> None:
    res = mod.estimate_delta_transfer(PRIMARY, MIRROR, bandwidth_mbps=80.0, region_count=2)
    assert res["full_snapshot_bytes"] == 20000
    assert res["delta_bytes"] == 10000
    assert res["total_egress_bytes"] == 20000
    assert res["savings_pct"] == 50.0


def test_validate_mirror_digests() -> None:
    ok = mod.validate_mirror_digests(PRIMARY, MIRROR)
    assert ok["valid"] is True
    assert ok["verified_pairs"] == 1

    bad_mirror = [{"id": "same", "version": "1.0.0", "sha256": H_B}, {"id": "x", "version": "1.0.0", "sha256": "short"}]
    bad = mod.validate_mirror_digests([PRIMARY[0]], bad_mirror)
    assert bad["valid"] is False
    assert len(bad["mismatched"]) == 1
    assert len(bad["invalid_format"]) == 1


def test_plan_sync_waves() -> None:
    plan = mod.plan_sync_waves(["us-east", "eu-west", "ap-south", "us-west"], canary_region="us-east", max_parallel=2)
    assert plan["waves"][0]["stage"] == "canary"
    assert plan["waves"][0]["regions"] == ["us-east"]
    assert plan["wave_count"] == 3


def test_build_rollback_pointers() -> None:
    rb = mod.build_rollback_pointers(PRIMARY, MIRROR, release_id="wave-10")
    assert rb["pointer_count"] == 3
    actions = {p["id"]: p["action"] for p in rb["pointers"]}
    assert actions == {"upd": "revert_version", "old": "restore_removed", "new": "delete_uploaded"}


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("plan_sync_waves", {"regions": ["r1", "r2"]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "plan_sync_waves"

    assert mod.handle_tool("plan_sync_waves", {"regions": ["r1"], "canary_region": "missing"})["ok"] is False
    assert mod.handle_tool("estimate_delta_transfer", {"primary": [], "mirror": [], "bandwidth_mbps": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "plan_sync_waves", "--args", json.dumps({"regions": ["r1", "r2"], "canary_region": "r1"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["wave_count"] == 2

    assert mod.main(["--tool", "plan_sync_waves", "--args", "{bad"]) == 2
